package main

import (
	"regexp"
	"slices"
	"strconv"
	"strings"
	"unicode"
	"unicode/utf8"

	"github.com/neilotoole/sq/libsq/core/kind"
	"github.com/neilotoole/sq/libsq/driver"
)

// rule is sq's header rule with optional changes. The zero value is sq's rule as it is.
type rule struct {
	// repeat says when a first-row value that appears again in its column marks the row as data.
	repeat repeatCheck
	// commas reads "23,045" as a number. sq takes it for text.
	commas commaNumbers
	// years accepts a run of years, such as 2019,2020,2021, as column names.
	years bool
	// index accepts a blank first name over a row number, as pandas and R write.
	index bool
	// data takes a text table's first row for data if it has a date, an email address, a URL, a null
	// marker or a number with an exponent, and gives that its own stage. sq's rule does that too, but
	// lumps it in with weaker signs.
	data bool
}

type repeatCheck int

const (
	repeatAny   repeatCheck = iota // any repeat: sq's rule
	repeatFill                     // two columns repeat, or one value fills 5% of its column
	repeatWords                    // two columns repeat, or the row isn't mostly lowercase words
)

type commaNumbers int

const (
	commasText  commaNumbers = iota // text: sq's rule
	commasPlain                     // "23,045" is a number
	commasMoney                     // so are "$23,045", "$5" and "12%"
)

// stage is the part of the rule that decided.
type stage string

const (
	stageShort  stage = "short"  // fewer than two rows, or an empty first row, or (with rule.data) only blanks below
	stageTypes  stage = "types"  // a first-row value doesn't fit its column's type
	stageYears  stage = "years"  // see rule.years
	stageIndex  stage = "index"  // see rule.index
	stageData   stage = "data"   // see rule.data
	stageMixed  stage = "mixed"  // not all text, and nothing in the first row stands out
	stageClear  stage = "clear"  // all text, and a first-row value is blank, too long, or data such as a date
	stageRepeat stage = "repeat" // all text, and a first-row value appears again in its column
	stageOpen   stage = "open"   // all text, and nothing says it's data, so sq assumes a header
)

var stages = [...]stage{stageTypes, stageYears, stageIndex, stageMixed, stageClear, stageRepeat, stageOpen}

// sqStages are the ones where sq's model decides. In years, index and data, the rule is hardly ever wrong.
var sqStages = [...]stage{stageTypes, stageMixed, stageClear, stageRepeat, stageOpen}

// unsure reports whether the first row's text is all there is to go on. A model decides only these.
func (s stage) unsure() bool { return s == stageRepeat || s == stageOpen }

var (
	plainNumber = regexp.MustCompile(`^\s*[+-]?\d{1,3}(,\d{3})+(\.\d+)?\s*$`)
	moneyNumber = regexp.MustCompile(`^\s*[+-]?\s*\$?\s*(\d{1,3}(,\d{3})+|\d+)?(\.\d+)?\s*%?\s*$`)
)

// table is a sample's rows with their columns' types, as sq sees them. Finding the types takes nearly all
// of the time, so the rule variants share them.
type table struct {
	rows              [][]string
	first, all, below []kind.Kind // of the first row, of all rows, and of all but the first
}

func newTable(rows [][]string) (*table, error) {
	t := &table{rows: rows}
	if len(rows) < 2 || len(rows[0]) == 0 {
		return t, nil
	}
	var err error
	if t.first, err = driver.DetectHeaderKinds(rows[:1]); err != nil {
		return nil, err
	}
	if t.all, err = driver.DetectHeaderKinds(rows); err != nil {
		return nil, err
	}
	t.below, err = driver.DetectHeaderKinds(rows[1:])
	return t, err
}

// tables has a sample as each of commaNumbers reads it.
type tables [3]*table

func newTables(rows [][]string) (ts tables, err error) {
	if ts[commasText], err = newTable(rows); err != nil {
		return ts, err
	}
	last := ts[commasText]
	for _, cn := range [...]commaNumbers{commasPlain, commasMoney} {
		if plain, changed := cn.plain(rows); changed {
			if last, err = newTable(plain); err != nil {
				return ts, err
			}
		}
		ts[cn] = last
	}
	return ts, nil
}

// columns returns the tables with only the columns to keep, or all if keep is nil.
func (ts tables) columns(keep []bool) tables {
	if keep == nil {
		return ts
	}
	for i, t := range ts {
		n := &table{rows: make([][]string, len(t.rows))}
		for r, row := range t.rows {
			n.rows[r] = pick(row, keep)
		}
		n.first, n.all, n.below = pick(t.first, keep), pick(t.all, keep), pick(t.below, keep)
		ts[i] = n
	}
	return ts
}

func pick[T any](all []T, keep []bool) []T {
	var some []T
	for i, v := range all {
		if i < len(keep) && keep[i] {
			some = append(some, v)
		}
	}
	return some
}

func (ru rule) detect(ts tables) (bool, stage, error) {
	t := ts[ru.commas]
	rows := t.rows
	if len(rows) < 2 || len(rows[0]) == 0 {
		return false, stageShort, nil
	}
	if ru.index && blankOverRowNumbers(rows) {
		return true, stageIndex, nil
	}
	for c := range t.all {
		if c >= len(t.first) || c >= len(t.below) || t.below[c] == kind.Text ||
			strings.TrimSpace(rows[0][c]) == "" || !hasValueBelow(rows, c) {
			continue
		}
		if t.first[c] != t.below[c] && t.all[c] != t.below[c] {
			return true, stageTypes, nil
		}
	}
	if ru.years && yearNames(rows) {
		return true, stageYears, nil
	}
	return ru.textHeader(rows, t.below)
}

// isSureData reports whether a value is a date, an email address, a URL, a null marker or a number
// with an exponent.
func isSureData(v string) bool {
	v = strings.TrimSpace(strings.Map(plainSpace, v))
	return emailRegex.MatchString(v) || urlRegex.MatchString(v) || expNumRegex.MatchString(v) ||
		nullRegex.MatchString(v) || dateRegex.MatchString(v)
}

// textHeader is sq's isTextHeader.
func (ru rule) textHeader(rows [][]string, below []kind.Kind) (bool, stage, error) {
	var hasText bool
	for c := range below {
		if !hasValueBelow(rows, c) {
			continue
		}
		if below[c] != kind.Text {
			return false, stageMixed, nil
		}
		hasText = true
	}
	if !hasText && ru.data {
		return false, stageShort, nil
	}
	if !hasText || len(rows[0]) < len(below) {
		return false, stageMixed, nil
	}
	if ru.data && slices.ContainsFunc(rows[0], isSureData) {
		return false, stageData, nil
	}
	for _, v := range rows[0] {
		name := strings.TrimSpace(strings.Map(plainSpace, v))
		if name == "" || utf8.RuneCountInString(name) > maxHeaderNameLen {
			return false, stageClear, nil
		}
		if isData, err := isDataValue(name); err != nil || isData {
			return false, stageClear, err
		}
	}
	if columns, fill := repeats(rows); columns > 0 {
		data := columns >= 2
		switch ru.repeat {
		case repeatAny:
			data = true
		case repeatFill:
			data = data || fill >= 0.05
		case repeatWords:
			data = data || !lowercaseWords(rows[0])
		}
		return !data, stageRepeat, nil
	}
	return true, stageOpen, nil
}

// repeats returns how many columns have their first-row value again further down, and the largest share of
// a column's values that such a value fills.
func repeats(rows [][]string) (columns int, fill float64) {
	for c, v := range rows[0] {
		name := strings.TrimSpace(v)
		var same, filled int
		for _, row := range rows[1:] {
			if c >= len(row) {
				continue
			}
			below := strings.TrimSpace(row[c])
			if below == name {
				same++
			}
			if below != "" {
				filled++
			}
		}
		if same > 0 {
			columns++
			fill = max(fill, float64(same)/float64(max(filled, 1)))
		}
	}
	return columns, fill
}

// lowercaseWords reports whether a row has no digits, and most of its values start with a lowercase letter.
func lowercaseWords(row []string) bool {
	var lower int
	for _, v := range row {
		if strings.ContainsFunc(v, unicode.IsDigit) {
			return false
		}
		if r, _ := utf8.DecodeRuneInString(strings.TrimSpace(v)); unicode.IsLower(r) {
			lower++
		}
	}
	return float64(lower) >= 0.6*float64(len(row))
}

// plain rewrites such numbers without their commas and signs, and reports whether there were any.
func (cn commaNumbers) plain(rows [][]string) (out [][]string, changed bool) {
	number, marks := plainNumber, ","
	if cn == commasMoney {
		number, marks = moneyNumber, ",$% "
	}
	out = make([][]string, len(rows))
	for i, row := range rows {
		out[i] = append([]string(nil), row...)
		for c, v := range row {
			if strings.ContainsAny(v, marks) && strings.ContainsFunc(v, unicode.IsDigit) && number.MatchString(v) {
				changed = true
				out[i][c] = strings.Map(func(r rune) rune {
					if strings.ContainsRune(marks, r) {
						return -1
					}
					return r
				}, v)
			}
		}
	}
	return out, changed
}

func year(s string) (int, bool) {
	n, err := strconv.Atoi(strings.TrimSpace(s))
	return n, err == nil && n >= 1900 && n <= 2100
}

// yearNames reports whether two neighbors in the first row are consecutive years, over columns that
// don't hold years themselves.
func yearNames(rows [][]string) bool {
	holdsYears := func(c int) bool {
		var years, filled int
		for _, row := range rows[1:] {
			if c < len(row) && strings.TrimSpace(row[c]) != "" {
				filled++
				if _, ok := year(row[c]); ok {
					years++
				}
			}
		}
		return filled == 0 || 2*years >= filled
	}
	for c := 1; c < len(rows[0]); c++ {
		a, okA := year(rows[0][c-1])
		b, okB := year(rows[0][c])
		if okA && okB && (b-a == 1 || a-b == 1) && !holdsYears(c-1) && !holdsYears(c) {
			return true
		}
	}
	return false
}

// blankOverRowNumbers reports whether only the first name is blank, and its column counts up by one.
func blankOverRowNumbers(rows [][]string) bool {
	if len(rows) < 3 || len(rows[0]) < 2 {
		return false
	}
	for c, v := range rows[0] {
		if (strings.TrimSpace(v) == "") != (c == 0) {
			return false
		}
	}
	var last int
	for i, row := range rows[1:] {
		n, err := strconv.Atoi(strings.TrimSpace(row[0]))
		if err != nil || (i > 0 && n != last+1) {
			return false
		}
		last = n
	}
	return true
}
