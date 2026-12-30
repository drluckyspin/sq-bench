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
	Stage   stage           `json:"stage,omitempty"` // the part of sq's rule that decided
	Base    stage           `json:"base,omitempty"`  // the same for modelRule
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
	timing := fs.Bool("time", false, "measure how long sq's rule and each model take, on one CPU")
	top := fs.Bool("top", false, "write the first four rows of copies that a model decides")
	if err := fs.Parse(args); err != nil {
		return err
	}
	if *out == "" || fs.NArg() != 1 {
		return errors.New("need -out and one file of samples")
	}

	l := &lab{hide: map[string]bool{}, features: list(*feats), views: list(*views), top: *top, always: *always}
	for _, name := range list(*hide) {
		l.hide[name] = true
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
	copies := []struct {
		name, text string
		tables     tables
		err        error
	}{{name: "header", text: s.Text}, {name: "data", text: s.Text[s.Cut:]}}
	var readable int
	for i := range copies {
		c := &copies[i]
		var rows [][]string
		if rows, c.err = readSample(c.text); c.err != nil {
			continue
		}
		readable++
		var err error
		if c.tables, err = newTables(rows); err != nil {
			return nil, err
		}
		header, _, err := rule{}.detect(c.tables)
		if err != nil {
			return nil, err
		}
		start := time.Now()
		want, err := driver.DetectHeaderRow(rows)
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
			if len(l.hide) > 0 && len(native.tables[0].rows) > 0 {
				keep = l.withoutHidden(native.tables[0].rows[0], keep)
			}
		} else if view != "all" {
			continue
		}
		for _, c := range copies {
			r := &result{ID: s.ID, Group: s.Group, Copy: c.name, View: view}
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
	for _, m := range l.models {
		header := base
		if r.Asked || (m.Always && st != stageShort) {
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
		if r.features, err = features(l.features, rows, st, l.words); err != nil {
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
