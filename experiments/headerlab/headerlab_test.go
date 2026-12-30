package main

import (
	"math"
	"math/rand/v2"
	"reflect"
	"strings"
	"testing"

	"github.com/neilotoole/sq/libsq/driver"
)

func detect(t *testing.T, ru rule, csv string) (bool, stage) {
	t.Helper()
	rows, err := readSample(csv)
	if err != nil {
		t.Fatal(err)
	}
	ts, err := newTables(rows)
	if err != nil {
		t.Fatal(err)
	}
	header, st, err := ru.detect(ts)
	if err != nil {
		t.Fatal(err)
	}
	return header, st
}

// The copied parts of sq's rule must always agree with sq, or the variants would be variants of something
// else. `headerlab cases` checks this for every sample too.
func TestCopyMatchesSq(t *testing.T) {
	values := []string{
		"", " ", "\u00a0", "name", "Name", "total amount", "id", "x1", "1", "2", "-3.5", "1e5", "23,045", "$5", "12%",
		"true", "false", "null", "N/A", `\N`, "2019", "2020", "2024-01-02", "02JAN24", "Jan 2, 2024", "15:04",
		"2024-01-02T10:00:00Z", "a@b.com", "https://sq.io", "molecular function", strings.Repeat("long ", 30),
	}
	r := rand.New(rand.NewPCG(1, 2))
	stages := map[stage]int{}
	for range 20000 {
		width := 1 + r.IntN(4)
		pool := make([][]string, width) // few values for each column, so that they repeat and have one type
		for c := range pool {
			for range 1 + r.IntN(4) {
				pool[c] = append(pool[c], values[r.IntN(len(values))])
			}
		}
		rows := make([][]string, r.IntN(6))
		for i := range rows {
			n := width
			if r.IntN(20) == 0 {
				n = 1 + r.IntN(width)
			}
			for c := range n {
				v := pool[c][r.IntN(len(pool[c]))]
				if i == 0 && r.IntN(2) == 0 {
					v = values[r.IntN(len(values))]
				}
				rows[i] = append(rows[i], v)
			}
		}
		want, err := driver.DetectHeaderRow(rows)
		if err != nil {
			t.Fatal(err)
		}
		ts, err := newTables(rows)
		if err != nil {
			t.Fatal(err)
		}
		got, st, err := rule{}.detect(ts)
		if err != nil {
			t.Fatal(err)
		}
		if got != want {
			t.Fatalf("the copy says %t, and sq says %t, for %q", got, want, rows)
		}
		stages[st]++
	}
	for _, st := range []stage{stageShort, stageTypes, stageMixed, stageClear, stageRepeat, stageOpen} {
		if stages[st] < 20 {
			t.Errorf("only %d tables were decided by %q", stages[st], st)
		}
	}
}

func TestVariants(t *testing.T) {
	goTerms := "label,molecular function\n" + strings.Repeat("a,protein binding\n", 30) + "molecular,molecular function\n"
	for _, tt := range []struct {
		name     string
		csv      string
		variant  rule
		sq, want bool
	}{
		{"one repeated name, all lowercase", goTerms, rule{repeat: repeatWords}, false, true},
		{"one repeated name that's rare", goTerms, rule{repeat: repeatFill}, false, true},
		{"one repeated name that's common", "x,yes\na,yes\nb,no\n", rule{repeat: repeatFill}, false, false},
		{"one repeated value, not lowercase", "Ann,Lyon\nBob,Lyon\nCy,Nice\n", rule{repeat: repeatWords}, false, false},
		{"two repeated values", "a,b\na,b\nc,d\n", rule{repeat: repeatWords}, false, false},
		{"a comma in the first row alone", "North,\"23,045\"\nSouth,987\nEast,40\n", rule{commas: commasPlain}, true, false},
		{"commas below a name", "area,sales\nNorth,\"23,045\"\nSouth,\"1,987\"\n", rule{commas: commasPlain}, true, true},
		{"a dollar sign in the first row alone", "Ann,$2384.00\nBob,695.70\n", rule{commas: commasMoney}, true, false},
		{"a percent sign in the first row alone", "Ann,0.7%\nBob,12\n", rule{commas: commasMoney}, true, false},
		{"a phone number isn't a number", "Ann,919-552\nBob,919\n", rule{commas: commasMoney}, true, true},
		{"years over numbers", "sex,2019,2020\nF,500,600\nM,700,800\n", rule{years: true}, false, true},
		{"years over years", "a,2019,2020\nb,2018,2019\nc,2011,2012\n", rule{years: true}, false, false},
		{"years that don't follow each other", "a,1999,2020\nb,500,600\nc,7,8\n", rule{years: true}, false, false},
		{"blank over row numbers", ",name,city\n0,Ann,Lyon\n1,Bob,Nice\n2,Cy,Metz\n", rule{index: true}, false, true},
		{"blank over other numbers", ",name,city\n0,Ann,Lyon\n5,Bob,Nice\n2,Cy,Metz\n", rule{index: true}, false, false},
	} {
		t.Run(tt.name, func(t *testing.T) {
			if got, st := detect(t, rule{}, tt.csv); got != tt.sq {
				t.Errorf("sq's rule says %t (%s), want %t", got, st, tt.sq)
			}
			if got, st := detect(t, tt.variant, tt.csv); got != tt.want {
				t.Errorf("the variant says %t (%s), want %t", got, st, tt.want)
			}
		})
	}
}

func TestTokens(t *testing.T) {
	w := &wordVectors{dim: 2, vocab: map[string]int{}}
	for i, piece := range strings.Fields("un ##aff ##able cafe _ id , 中 ##1 x") {
		w.vocab[piece] = i
		w.table = append(w.table, float32(i), 1)
	}
	for text, want := range map[string][]int{
		"Unaffable":        {0, 1, 2},
		"CAFÉ,  café":      {3, 6, 3},
		"cafe_id":          {3, 4, 5},
		"x1\u200bid":       nil, // one word, with no known end
		"x1 unknown id":    {9, 8, 5},
		"中中":               {7, 7},
		"":                 nil,
		"\u00a0cafe\tid\n": {3, 5},
	} {
		if got := w.tokens(text); !reflect.DeepEqual(got, want) {
			t.Errorf("tokens(%q) = %v, want %v", text, got, want)
		}
	}
	if v := w.embed("cafe id"); math.Abs(float64(dot(v, v))-1) > 1e-6 {
		t.Errorf("embed gives a vector of length² %v, want 1", dot(v, v))
	}
	if v := w.embed("?"); v != nil {
		t.Errorf("embed of unknown words = %v, want nil", v)
	}
}

func TestFeaturesHandleOddRows(t *testing.T) {
	w := &wordVectors{dim: 1, vocab: map[string]int{"a": 0}, table: []float32{1}}
	for _, rows := range [][][]string{
		{{"a"}, {"b"}},
		{{""}, {""}},
		{{"a", "b", "c"}, {"a"}, {}},
		{{"\xff\xfe"}, {"é"}},
		{make([]string, 500), make([]string, 500)},
	} {
		for name, x := range map[string][]float32{
			"letters": letterFeatures(rows), "shape": shapeFeatures(rows), "vectors": w.features(rows),
		} {
			for i, v := range x {
				if math.IsNaN(float64(v)) || math.IsInf(float64(v), 0) {
					t.Errorf("%s[%d] = %v for %q", name, i, v, rows)
				}
			}
		}
	}
}

func BenchmarkLetters(b *testing.B) {
	rows := benchRows()
	for b.Loop() {
		letterFeatures(rows)
	}
}

func BenchmarkShape(b *testing.B) {
	rows := benchRows()
	for b.Loop() {
		shapeFeatures(rows)
	}
}

func BenchmarkSqRule(b *testing.B) {
	rows := benchRows()
	for b.Loop() {
		if _, err := driver.DetectHeaderRow(rows); err != nil {
			b.Fatal(err)
		}
	}
}

// benchRows is a typical text table with 10 columns.
func benchRows() [][]string {
	rows := make([][]string, sampleSize)
	for i := range rows {
		for c := range 10 {
			rows[i] = append(rows[i], strings.Repeat(string(rune('a'+(i+c)%26)), 6)+" Street, Springfield")
		}
	}
	return rows
}

func TestDisguise(t *testing.T) {
	rows := [][]string{{"First Name", "id", "a@b.com", "12 Jan 2024", "N/A", "Café"}, {"name name", "", "7", "1.5e3", "TRUE", "id"}}
	for how, want := range map[string][]string{
		"latin":  {"Duzch Nopi", "ug", "a@b.com", "12 Jan 2024", "N/A", "Café"},
		"arabic": nil,
		"han":    nil,
	} {
		got, err := disguised(rows, how)
		if err != nil {
			t.Fatal(err)
		}
		if want != nil && !reflect.DeepEqual(got[0], want) {
			t.Errorf("%s: got %q, want %q", how, got[0], want)
		}
		if got[0][1] != got[1][5] || got[0][1] == "id" {
			t.Errorf("%s: \"id\" became %q and %q", how, got[0][1], got[1][5])
		}
		if !reflect.DeepEqual(got[0][2:], rows[0][2:]) || got[1][4] != "TRUE" || got[1][1] != "" {
			t.Errorf("%s: these had to stay as they are: %q", how, got)
		}
	}
	if _, err := disguised(rows, "klingon"); err == nil {
		t.Error("want an error for a language that doesn't exist")
	}
}
