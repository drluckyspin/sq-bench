package main

import (
	"hash/fnv"
	"math"
	"strings"
	"unicode"
	"unicode/utf8"
)

// The features that describe how the first row's text differs from the text below it. Training reads them
// from `headerlab cases`, so this is the only implementation.

const (
	numLetters  = 2 * hashSize
	hashSize    = 2048 // buckets for letter pairs and triples
	maxColumns  = 40
	maxCellText = 40  // bytes of a cell that letter patterns look at
	maxText     = 200 // bytes of a cell that anything else looks at. Names are at most 100 characters.
	gramScale   = 10  // letter patterns are tiny averages, so bring them near the size of the other features

	numRowShape = 12
	numColumn   = 15
	numShape    = 2*numRowShape + numColumn
)

// letterFeatures has the first row's letter patterns, and then how they differ from the rows below.
func letterFeatures(rows [][]string) []float32 {
	rows = trimmed(rows)
	x := make([]float32, numLetters)
	first, diff := x[:hashSize], x[hashSize:]
	addLetters(first, rows[0], 1)
	copy(diff, first)
	some := someBelow(rows)
	for _, row := range some {
		addLetters(diff, row, -1/float32(len(some)))
	}
	return x
}

// shapeFeatures has the first row's shape, how it differs from the rows below, and how each value fits its
// column. These look at lengths, digits, capitals and repetition, but not at which letters there are.
func shapeFeatures(rows [][]string) []float32 {
	rows = trimmed(rows)
	x := make([]float32, numShape)
	first, diff := x[:numRowShape], x[numRowShape:2*numRowShape]
	copy(first, rowShape(rows[0], len(rows[0])))
	copy(diff, first)
	some := someBelow(rows)
	for _, row := range some {
		for i, v := range rowShape(row, len(rows[0])) {
			diff[i] -= v / float32(len(some))
		}
	}
	copy(x[2*numRowShape:], columnFeatures(rows))
	return x
}

// someBelow picks a few rows to stand for all of those below the first: the next three, and two from the
// middle.
func someBelow(rows [][]string) [][]string {
	below := rows[1:]
	some := append([][]string(nil), below[:min(3, len(below))]...)
	if len(below) > 6 {
		some = append(some, below[len(below)/2], below[len(below)/2+1])
	}
	return some
}

// trimmed bounds the time that wide tables and long texts, such as map outlines, take.
func trimmed(rows [][]string) [][]string {
	out := make([][]string, len(rows))
	for i, row := range rows {
		out[i] = make([]string, min(len(row), maxColumns))
		for c := range out[i] {
			v := strings.TrimSpace(row[c])
			if len(v) > maxText {
				v = strings.ToValidUTF8(v[:maxText], "")
			}
			out[i][c] = v
		}
	}
	return out
}

// addLetters adds the average of the row's cells' letter pairs and triples, hashed into buckets.
func addLetters(x []float32, row []string, weight float32) {
	var filled int
	for _, v := range row {
		if v != "" {
			filled++
		}
	}
	if filled == 0 {
		return
	}
	for _, v := range row {
		if v == "" {
			continue
		}
		b := []byte("\x02" + strings.ToLower(v[:min(len(v), maxCellText)]) + "\x03")
		for _, n := range [...]int{2, 3} {
			if len(b) < n {
				continue
			}
			w := weight * gramScale / float32(filled*(len(b)-n+1))
			for i := 0; i+n <= len(b); i++ {
				h := fnv.New32a()
				h.Write(b[i : i+n])
				x[h.Sum32()%hashSize] += w
			}
		}
	}
}

// rowShape describes a row without its letters.
func rowShape(row []string, columns int) []float32 {
	var filled, runes, digits, letters, spaces, under, noLetters, long, lower, upper, caps float32
	distinct := map[string]bool{}
	for _, v := range row {
		if v == "" {
			continue
		}
		filled++
		distinct[v] = true
		n := utf8.RuneCountInString(v)
		runes += float32(min(n, 100))
		if n > 60 {
			long++
		}
		var hasLetter, hasLower bool
		for _, r := range v {
			switch {
			case unicode.IsDigit(r):
				digits += 1 / float32(n)
			case unicode.IsLetter(r):
				letters += 1 / float32(n)
				hasLetter = true
				hasLower = hasLower || unicode.IsLower(r)
			case r == ' ':
				spaces += 1 / float32(n)
			case r == '_':
				under++
			}
		}
		if !hasLetter {
			noLetters++
		} else if !hasLower {
			caps++
		}
		if r, _ := utf8.DecodeRuneInString(v); unicode.IsLower(r) {
			lower++
		} else if unicode.IsUpper(r) {
			upper++
		}
	}
	n := max(filled, 1)
	return []float32{
		filled / float32(max(columns, 1)), runes / n / 50, digits / n, letters / n, spaces / n,
		min(under/n, 2), noLetters / n, long / n, lower / n, upper / n, caps / n, float32(len(distinct)) / n,
	}
}

// columnFeatures compares each first-row value with the values below it, and, as a baseline, the second
// row's value with the values below that.
func columnFeatures(rows [][]string) []float32 {
	var n, sameMask, nextMask, lenDiff, nextLen, prefix, suffix, words, nextWords, repeat, maxFill float32
	var minMask, minWords float32 = 1, 1
	for c, name := range rows[0] {
		var below []string
		for _, row := range rows[1:] {
			if c < len(row) && row[c] != "" {
				below = append(below, row[c])
			}
		}
		if name == "" || len(below) == 0 {
			continue
		}
		n++
		m := maskShare(name, below)
		w := wordShare(name, below)
		sameMask += m
		words += w
		minMask, minWords = min(minMask, m), min(minWords, w)
		lenDiff += lengthDiff(name, below)
		if len(below) > 1 {
			nextMask += maskShare(below[0], below[1:])
			nextWords += wordShare(below[0], below[1:])
			nextLen += lengthDiff(below[0], below[1:])
		}
		p, s := sharedEnds(below)
		if p != "" && !strings.HasPrefix(name, p) {
			prefix++
		}
		if s != "" && !strings.HasSuffix(name, s) {
			suffix++
		}
		var same float32
		for _, v := range below {
			if v == name {
				same++
			}
		}
		if same > 0 {
			repeat++
			maxFill = max(maxFill, same/float32(len(below)))
		}
	}
	d := max(n, 1)
	var one float32
	if repeat == 1 {
		one = 1
	}
	return []float32{
		sameMask / d, (sameMask - nextMask) / d, minMask, lenDiff / d, (lenDiff - nextLen) / d,
		prefix / d, suffix / d, words / d, (words - nextWords) / d, minWords,
		repeat / d, min(repeat, 5) / 5, one, maxFill, float32(math.Log1p(float64(len(rows)))) / 5,
	}
}

// mask reduces a value to its pattern, such as "Aa 9" for "Main 42".
func mask(s string) string {
	var b strings.Builder
	var last rune
	for _, r := range s {
		switch {
		case unicode.IsDigit(r):
			r = '9'
		case unicode.IsUpper(r):
			r = 'A'
		case unicode.IsLetter(r):
			r = 'a'
		}
		if r != last {
			b.WriteRune(r)
			last = r
		}
	}
	return b.String()
}

func maskShare(name string, below []string) float32 {
	want := mask(name)
	var same float32
	for _, v := range below {
		if mask(v) == want {
			same++
		}
	}
	return same / float32(len(below))
}

func wordsOf(s string) []string {
	return strings.FieldsFunc(strings.ToLower(s), func(r rune) bool { return !unicode.IsLetter(r) && !unicode.IsDigit(r) })
}

// wordShare is the share of the value's words that some value below has too.
func wordShare(name string, below []string) float32 {
	words := wordsOf(name)
	if len(words) == 0 {
		return 0
	}
	seen := map[string]bool{}
	for _, v := range below {
		for _, w := range wordsOf(v) {
			seen[w] = true
		}
	}
	var hit float32
	for _, w := range words {
		if seen[w] {
			hit++
		}
	}
	return hit / float32(len(words))
}

// lengthDiff is how unusual the value's length is for its column, from 0 to 1.
func lengthDiff(name string, below []string) float32 {
	var sum, squares float64
	for _, v := range below {
		n := float64(utf8.RuneCountInString(v))
		sum += n
		squares += n * n
	}
	mean := sum / float64(len(below))
	sd := math.Sqrt(max(squares/float64(len(below))-mean*mean, 0))
	return float32(min(math.Abs(float64(utf8.RuneCountInString(name))-mean)/(sd+1), 5) / 5)
}

// sharedEnds returns the start and end that all the values share, if they're at least 2 bytes and the
// values aren't all the same.
func sharedEnds(below []string) (prefix, suffix string) {
	if len(below) < 3 {
		return "", ""
	}
	prefix, suffix = below[0], below[0]
	same := true
	for _, v := range below[1:] {
		same = same && v == below[0]
		for !strings.HasPrefix(v, prefix) {
			prefix = prefix[:len(prefix)-1]
		}
		for !strings.HasSuffix(v, suffix) {
			suffix = suffix[1:]
		}
	}
	if same || len(prefix) < 2 {
		prefix = ""
	}
	if same || len(suffix) < 2 {
		suffix = ""
	}
	return prefix, suffix
}
