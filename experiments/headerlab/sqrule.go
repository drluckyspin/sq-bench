package main

// The parts of sq's header rule and CSV reader that sq doesn't export, copied from sq v0.60.1
// (libsq/driver/ingest.go and drivers/csv/ingest.go), so that variants of the rule can be tried. The
// unchanged rule is always run through sq itself, with driver.DetectHeaderRow, and TestCopyMatchesSq and
// `headerlab cases` check that this copy agrees with it.
//
// sq is MIT licensed. Copyright (c) 2014-2023 Neil O'Toole <neilotoole@apache.org>

import (
	"encoding/csv"
	"errors"
	"io"
	"regexp"
	"strings"
	"unicode"

	"github.com/neilotoole/sq/libsq/core/kind"
)

const (
	sampleSize       = 256 // sq's default ingest.sample-size
	maxHeaderNameLen = 100
)

// crFilterReader turns a lone \r into \n.
type crFilterReader struct{ r io.Reader }

func (r *crFilterReader) Read(p []byte) (n int, err error) {
	n, err = r.r.Read(p)
	for i := 0; i < n; i++ {
		if p[i] == '\r' && (i+1 >= n || p[i+1] != '\n') {
			p[i] = '\n'
		}
	}
	return n, err
}

// readSample reads the rows that sq would look at.
func readSample(text string) ([][]string, error) {
	cr := csv.NewReader(&crFilterReader{r: strings.NewReader(strings.TrimPrefix(text, "\ufeff"))})
	var rows [][]string
	for len(rows) < sampleSize {
		row, err := cr.Read()
		if errors.Is(err, io.EOF) {
			break
		}
		if err != nil {
			return nil, err
		}
		rows = append(rows, row)
	}
	return rows, nil
}

func plainSpace(r rune) rune {
	if unicode.IsSpace(r) {
		return ' '
	}
	return r
}

func hasValueBelow(rows [][]string, c int) bool {
	for _, row := range rows[1:] {
		if c < len(row) && strings.TrimSpace(row[c]) != "" {
			return true
		}
	}
	return false
}

var (
	emailRegex  = regexp.MustCompile(`^[^\s@]+@[^\s@]+\.[^\s@]+$`)
	urlRegex    = regexp.MustCompile(`^[a-zA-Z][a-zA-Z0-9+.\-]*://\S+$`)
	expNumRegex = regexp.MustCompile(`^[+-]?(\d+\.?\d*|\.\d+)[eE][+-]?\d+$`)
	nullRegex   = regexp.MustCompile(`^(?i:null|n/a|\\n)$`)
	dateRegex   = newDateRegex()
)

func newDateRegex() *regexp.Regexp {
	const (
		weekday = `((mon|tues?|wed(nes)?|thu(rs?)?|fri|sat(ur)?|sun)(day)?[ ,]+)?`
		month   = `(jan(uary)?|feb(ruary)?|mar(ch)?|apr(il)?|may|june?|july?|aug(ust)?|` +
			`sept?(ember)?|oct(ober)?|nov(ember)?|dec(ember)?)\.?`
		day  = `\d{1,2}(st|nd|rd|th)?`
		year = `(\d{4}|\d{2})`
		date = `(` +
			`\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}|` + // 01/02/2024
			day + `[ ./-]*` + month + `[ ,/-]*` + year + `|` + // 1 Jan 2024, 02JAN24
			month + `[ /-]+` + day + `[ ,/-]+` + year + `|` + // January 2, 2024
			`\d{4}[ ./-]*` + month + `[ ./-]*` + day + // 2024-Jan-02
			`)`
		dateTimeSep = `([ ,:t]+| at )`

		clock  = `\d{1,2}([:.]\d{2}){1,2}([:.,]\d+)?( ?[ap]\.?m\.?)?` // 15:04, 3:04:05 PM
		hour   = `\d{1,2} ?[ap]\.?m\.?`                               // 3 PM
		offset = `(utc|gmt)?[+-]\d{1,2}(:?\d{2})?`
		// After a date, any abbreviation in capitals is taken for a zone.
		zone = `( ?` + offset + `)?( ?(z|(?-i:[A-Z]{2,5})|[a-z]+(/[a-z_]+)+))?`
		// On its own, a time is more likely to be part of a name, such as
		// "09:00 MON", so only the best-known zones count.
		clockZone = `( ?(z|` + offset + `|utc|gmt|[ecmp][sd]t))?`
	)

	return regexp.MustCompile(`^(?i:` +
		weekday + date + dateTimeSep + `\d{1,2}[:.]\d{2}[:.]\d{2}(\D.*)?|` +
		weekday + date + `(` + dateTimeSep + `(` + clock + `|` + hour + `)` + zone + `)?|` +
		weekday + month + ` +\d{1,2} +` + clock + zone + `( \d{4})?|` + // Jan 3 15:04:05 UTC 2024
		clock + clockZone + `|` +
		`\d{8}t\d{4,6}(\.\d+)?(z|` + offset + `)?` + // 20240102T100000Z
		`)$`)
}

func isDataValue(s string) (bool, error) {
	if !strings.ContainsFunc(s, unicode.IsLetter) ||
		emailRegex.MatchString(s) || urlRegex.MatchString(s) || expNumRegex.MatchString(s) ||
		nullRegex.MatchString(s) || dateRegex.MatchString(s) {
		return true, nil
	}

	d := kind.NewHeaderDetector()
	d.Sample(s)
	k, _, err := d.Detect()
	if err != nil {
		return false, err
	}
	return k != kind.Text, nil
}
