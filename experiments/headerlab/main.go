// Command headerlab runs candidate header rules and models on CSV samples. See ../README.md.
package main

import (
	"bufio"
	"compress/gzip"
	"encoding/binary"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"maps"
	"os"
	"path/filepath"
	"runtime"
	"slices"
	"strconv"
	"strings"
	"sync"
	"time"

	"github.com/neilotoole/sq/libsq/core/kind"
	"github.com/neilotoole/sq/libsq/driver"
)

type namedRule struct {
	name string
	rule rule
}

// rules are the variants of sq's rule to try. "sq" isn't here, because sq itself answers for it.
var rules = []namedRule{
	{"repeat-fill", rule{repeat: repeatFill}},
	{"repeat-words", rule{repeat: repeatWords}},
	{"commas", rule{commas: commasPlain}},
	{"money", rule{commas: commasMoney}},
	{"years", rule{years: true}},
	{"index", rule{index: true}},
	{"rules", rule{repeat: repeatWords, commas: commasMoney, years: true, index: true}},
}

// modelRule decides everything that a model isn't asked.
var modelRule = rule{commas: commasMoney, years: true, index: true}

// sqRule is what sq's model is for. It decides everything except sqStages.
var sqRule = rule{commas: commasMoney, years: true, index: true, data: true}

// sample is the start of a CSV file. The rows from Cut on are the copy without a header.
type sample struct {
	ID    string `json:"id"`
	Group string `json:"group"`
	Cut   int    `json:"cut"`
	Text  string `json:"text"`
}

// result is what every candidate said about one copy of a sample.
type result struct {
	ID    string `json:"id"`
	Group string `json:"group"`
	// Copy is "header" for the file as it is, or "data" without its first three rows.
	Copy string `json:"copy"`
	// View is "all", or "text" for the text columns alone.
	View string `json:"view"`
	// Error is why sq can't read the copy. Then there are no answers.
	Error string `json:"error,omitempty"`
	// Title marks a first row that's mostly blank, so it's a title over the table, not a header.
	Title   bool            `json:"title,omitempty"`
	Columns int             `json:"columns"`
	Rows    int             `json:"rows"`
	Limit   int             `json:"limit,omitempty"` // the most rows that the copy could have, see -limits
	Stage   stage           `json:"stage,omitempty"` // the part of sq's rule that decided
	Base    stage           `json:"base,omitempty"`  // the same for modelRule
	New     stage           `json:"new,omitempty"`   // the same for sqRule
	Answers map[string]bool `json:"answers,omitempty"`
	// Asked is whether models that aren't "always" get to decide.
	Asked  bool               `json:"asked,omitempty"`
	Scores map[string]float32 `json:"scores,omitempty"`
	Top    [][]string         `json:"top,omitempty"` // the first four rows

	features []float32
}

type lab struct {
	words    *wordVectors
	models   []*model
	hide     map[string]bool
	features []string
	views    []string
	limits   []int
	names    []map[string]bool
	disguise string
	top      bool
	always   bool

	mu    sync.Mutex
	times map[string][]time.Duration // by candidate, if they are to be measured
}

func main() {
	if len(os.Args) < 2 || os.Args[1] != "cases" {
		fmt.Fprintln(os.Stderr, "usage: headerlab cases -out FILE [flags] SAMPLES.jsonl.gz\nSee ../README.md.")
		os.Exit(2)
	}
	if err := cases(os.Args[2:]); err != nil {
		fmt.Fprintln(os.Stderr, "ERROR:", err)
		os.Exit(1)
	}
}

func cases(args []string) error {
	fs := flag.NewFlagSet("cases", flag.ExitOnError)
	out := fs.String("out", "", "file to write, one JSON object per copy")
	vectors := fs.String("vectors", "", "directory with a Model2Vec model")
	models := fs.String("models", "", "comma-separated model files to run")
	hide := fs.String("hide", "", "comma-separated column names to leave out")
	feats := fs.String("features", "", "comma-separated feature sets to write to OUT.f32, for training")
	always := fs.Bool("always", false, "write -features for every copy, not just those that models get to decide")
	views := fs.String("views", "all,text", "views of each sample")
	limits := fs.String("limits", "", "comma-separated numbers of rows to cut every copy to, for short files")
	names := fs.String("names", "", "comma-separated files with words that column names often have")
	disguise := fs.String("disguise", "", "replace all words with made-up ones: latin, arabic or han")
	timing := fs.Bool("time", false, "measure how long sq's rule and each model take, on one CPU")
	top := fs.Bool("top", false, "write the first four rows of copies that a model decides")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if *out == "" || fs.NArg() != 1 {
		return errors.New("need -out and one file of samples")
	}

	l := &lab{hide: map[string]bool{}, features: list(*feats), views: list(*views), top: *top, always: *always,
		disguise: *disguise}
	for _, name := range list(*hide) {
		l.hide[name] = true
	}
	for _, path := range list(*names) {
		data, err := os.ReadFile(path)
		if err != nil {
			return err
		}
		l.names = append(l.names, wordSet(strings.Fields(string(data))))
	}
	for _, v := range list(*limits) {
		n, err := strconv.Atoi(v)
		if err != nil || n < 2 {
			return fmt.Errorf("-limits: %q isn't a number of rows", v)
		}
		l.limits = append(l.limits, n)
	}
	var err error
	if *vectors != "" {
		if l.words, err = loadWordVectors(*vectors); err != nil {
			return err
		}
	}
	for _, path := range list(*models) {
		m, err := loadModel(path)
		if err != nil {
			return err
		}
		l.models = append(l.models, m)
	}
	if *timing {
		l.times = map[string][]time.Duration{}
	}
	if err = l.run(fs.Arg(0), *out); err != nil {
		return err
	}
	for _, name := range slices.Sorted(maps.Keys(l.times)) {
		t := l.times[name]
		slices.Sort(t)
		var sum time.Duration
		for _, d := range t {
			sum += d
		}
		fmt.Printf("%-16s %6d copies, mean %v, 99%% within %v, longest %v\n", name, len(t),
			(sum / time.Duration(len(t))).Round(time.Microsecond), t[len(t)*99/100].Round(time.Microsecond),
			t[len(t)-1].Round(time.Microsecond))
	}
	return nil
}

func list(s string) []string {
	return strings.FieldsFunc(s, func(r rune) bool { return r == ',' })
}

// run writes the results in the order of the samples.
func (l *lab) run(in, out string) error {
	f, err := os.Open(in)
	if err != nil {
		return err
	}
	defer f.Close()
	gz, err := gzip.NewReader(f)
	if err != nil {
		return err
	}
	if err = os.MkdirAll(filepath.Dir(out), 0o755); err != nil {
		return err
	}
	w, err := create(out)
	if err != nil {
		return err
	}
	defer w.f.Close()
	var fw *file
	if len(l.features) > 0 {
		if fw, err = create(strings.TrimSuffix(out, filepath.Ext(out)) + ".f32"); err != nil {
			return err
		}
		defer fw.f.Close()
	}

	type job struct {
		line    []byte
		results []*result
		err     error
		done    chan struct{}
	}
	jobs, order := make(chan *job, 64), make(chan *job, 256)
	var wg sync.WaitGroup
	workers := runtime.NumCPU()
	if l.times != nil {
		workers = 1
	}
	for range workers {
		wg.Go(func() {
			for j := range jobs {
				var s sample
				if j.err = json.Unmarshal(j.line, &s); j.err == nil {
					j.results, j.err = l.sample(&s)
				}
				if j.err != nil {
					j.err = fmt.Errorf("%s: %w", s.ID, j.err)
				}
				close(j.done)
			}
		})
	}
	var readErr error
	go func() {
		r := bufio.NewReaderSize(gz, 1<<20)
		for {
			line, err := r.ReadBytes('\n')
			if len(line) > 0 {
				j := &job{line: line, done: make(chan struct{})}
				order <- j
				jobs <- j
			}
			if err != nil {
				if !errors.Is(err, io.EOF) {
					readErr = err
				}
				break
			}
		}
		close(jobs)
		wg.Wait()
		close(order)
	}()

	enc := json.NewEncoder(w)
	enc.SetEscapeHTML(false)
	var firstErr error
	for j := range order {
		<-j.done
		if firstErr == nil {
			firstErr = j.err
		}
		if firstErr != nil {
			continue
		}
		for _, r := range j.results {
			if firstErr = enc.Encode(r); firstErr != nil {
				break
			}
			if r.features != nil {
				if firstErr = binary.Write(fw, binary.LittleEndian, r.features); firstErr != nil {
					break
				}
			}
		}
	}
	if err = errors.Join(firstErr, readErr, w.close()); err != nil || fw == nil {
		return err
	}
	return fw.close()
}

type file struct {
	*bufio.Writer
	f *os.File
}

func create(path string) (*file, error) {
	f, err := os.Create(path)
	if err != nil {
		return nil, err
	}
	return &file{bufio.NewWriterSize(f, 1<<20), f}, nil
}

func (w *file) close() error { return errors.Join(w.Flush(), w.f.Close()) }

func (l *lab) sample(s *sample) ([]*result, error) {
	copies := []*fileCopy{{name: "header"}, {name: "data"}}
	copies[0].rows, copies[0].err = readSample(s.Text)
	copies[1].rows, copies[1].err = readSample(s.Text[s.Cut:])
	if l.disguise != "" {
		for _, c := range copies {
			var err error
			if c.rows, err = disguised(c.rows, l.disguise); err != nil {
				return nil, err
			}
		}
	}
	if len(l.limits) == 0 {
		return l.copies(s, copies, 0)
	}
	var out []*result
	for _, limit := range l.limits {
		var short []*fileCopy
		for _, c := range copies {
			short = append(short, &fileCopy{name: c.name, rows: c.rows[:min(len(c.rows), limit)], err: c.err})
		}
		results, err := l.copies(s, short, limit)
		if err != nil {
			return nil, err
		}
		out = append(out, results...)
	}
	return out, nil
}

// fileCopy is a sample with or without its first three rows.
type fileCopy struct {
	name   string
	rows   [][]string
	tables tables
	err    error
}

func (l *lab) copies(s *sample, copies []*fileCopy, limit int) ([]*result, error) {
	var readable int
	for _, c := range copies {
		if c.err != nil {
			continue
		}
		readable++
		var err error
		if c.tables, err = newTables(c.rows); err != nil {
			return nil, err
		}
		header, _, err := rule{}.detect(c.tables)
		if err != nil {
			return nil, err
		}
		start := time.Now()
		want, err := driver.DetectHeaderRow(c.rows)
		l.took("sq", start)
		if err != nil {
			return nil, err
		}
		if header != want {
			return nil, fmt.Errorf("the copy of sq's rule says %t, and sq says %t", header, want)
		}
	}

	var out []*result
	for _, view := range l.views {
		var keep []bool // nil for all columns
		if native := copies[0]; readable == len(copies) {
			if view == "text" {
				if keep = textColumns(native.tables[commasMoney]); keep == nil {
					continue
				}
			}
			if len(l.hide) > 0 && len(native.rows) > 0 {
				keep = l.withoutHidden(native.rows[0], keep)
			}
		} else if view != "all" {
			continue
		}
		for _, c := range copies {
			r := &result{ID: s.ID, Group: s.Group, Copy: c.name, View: view, Limit: limit}
			if c.err != nil {
				r.Error = c.err.Error()
			} else if err := l.answer(r, c.tables.columns(keep)); err != nil {
				return nil, err
			}
			out = append(out, r)
		}
	}
	return out, nil
}

func (l *lab) answer(r *result, ts tables) (err error) {
	rows := ts[commasText].rows
	r.Rows = len(rows)
	if len(rows) > 0 {
		r.Columns = len(rows[0])
		r.Title = r.Copy == "header" && isTitle(rows[0])
	}
	r.Answers = map[string]bool{}
	if r.Answers["sq"], r.Stage, err = (rule{}).detect(ts); err != nil {
		return err
	}
	for _, nr := range rules {
		if r.Answers[nr.name], _, err = nr.rule.detect(ts); err != nil {
			return err
		}
	}
	base, st, err := modelRule.detect(ts)
	if err != nil {
		return err
	}
	r.Answers["base"], r.Base, r.Asked = base, st, st.unsure()
	newHeader, newStage, err := sqRule.detect(ts)
	if err != nil {
		return err
	}
	r.New = newStage
	for _, m := range l.models {
		header, st := base, st
		if len(m.Keep) > 0 {
			header, st = newHeader, newStage
		}
		if r.Asked || (m.Always && st != stageShort && !slices.Contains(m.Keep, st)) {
			start := time.Now()
			p, err := m.score(rows, st, l.words)
			l.took(m.Name, start)
			if err != nil {
				return err
			}
			if r.Scores == nil {
				r.Scores = map[string]float32{}
			}
			r.Scores[m.Name], header = p, p >= m.Threshold
		}
		r.Answers[m.Name] = header
	}
	if len(l.features) > 0 && (r.Asked || (l.always && st != stageShort)) {
		if slices.Contains(l.features, "sq") {
			st = newStage
		}
		if r.features, err = features(l.features, rows, st, l.words, l.names); err != nil {
			return err
		}
	}
	if r.Asked && l.top {
		r.Top = trimmed(rows[:min(len(rows), 4)])
	}
	return nil
}

func (l *lab) took(name string, start time.Time) {
	if l.times == nil {
		return
	}
	d := time.Since(start)
	l.mu.Lock()
	defer l.mu.Unlock()
	l.times[name] = append(l.times[name], d)
}

// isTitle reports whether at most a quarter of a wide row is filled.
func isTitle(row []string) bool {
	var filled int
	for _, v := range row {
		if strings.TrimSpace(v) != "" {
			filled++
		}
	}
	return len(row) > 2 && 4*filled <= len(row)
}

// textColumns picks the columns with text below the header, or returns nil if there are none.
func textColumns(t *table) []bool {
	if len(t.rows) < 2 {
		return nil
	}
	keep := make([]bool, len(t.rows[0]))
	var any bool
	for c := range keep {
		if c < len(t.below) && t.below[c] == kind.Text && hasValueBelow(t.rows, c) {
			keep[c], any = true, true
		}
	}
	if !any {
		return nil
	}
	return keep
}

func (l *lab) withoutHidden(header []string, keep []bool) []bool {
	out := make([]bool, len(header))
	for c, name := range header {
		out[c] = (keep == nil || keep[c]) && !l.hide[name]
	}
	return out
}
