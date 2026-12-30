package main

import (
	"encoding/binary"
	"encoding/json"
	"fmt"
	"math"
	"os"
	"path/filepath"
	"strings"
	"unicode"

	"golang.org/x/text/unicode/norm"
)

// wordVectors is a Model2Vec embedding table, such as potion-base-2M. A text's vector is the average of
// its tokens' vectors, so it needs no neural network.
type wordVectors struct {
	vocab map[string]int
	dim   int
	table []float32
}

func loadWordVectors(dir string) (*wordVectors, error) {
	var tok struct {
		Model struct {
			Vocab map[string]int `json:"vocab"`
		} `json:"model"`
	}
	b, err := os.ReadFile(filepath.Join(dir, "tokenizer.json"))
	if err != nil {
		return nil, err
	}
	if err = json.Unmarshal(b, &tok); err != nil {
		return nil, err
	}
	if b, err = os.ReadFile(filepath.Join(dir, "model.safetensors")); err != nil {
		return nil, err
	}
	if len(b) < 8 {
		return nil, fmt.Errorf("model.safetensors is too short")
	}
	n := binary.LittleEndian.Uint64(b)
	if n > uint64(len(b)-8) {
		return nil, fmt.Errorf("model.safetensors has a bad header")
	}
	var head struct {
		Embeddings struct {
			Dtype   string `json:"dtype"`
			Shape   []int  `json:"shape"`
			Offsets []int  `json:"data_offsets"`
		} `json:"embeddings"`
	}
	if err = json.Unmarshal(b[8:8+n], &head); err != nil {
		return nil, err
	}
	e, data := head.Embeddings, b[8+n:]
	if e.Dtype != "F32" || len(e.Shape) != 2 || len(e.Offsets) != 2 || e.Offsets[1] > len(data) ||
		e.Offsets[1]-e.Offsets[0] != 4*e.Shape[0]*e.Shape[1] {
		return nil, fmt.Errorf("model.safetensors isn't the expected table of 32-bit floats")
	}
	w := &wordVectors{vocab: tok.Model.Vocab, dim: e.Shape[1], table: make([]float32, e.Shape[0]*e.Shape[1])}
	for i := range w.table {
		w.table[i] = math.Float32frombits(binary.LittleEndian.Uint32(data[e.Offsets[0]+4*i:]))
	}
	return w, nil
}

// tokens splits text as BERT's uncased tokenizer does, and leaves out unknown words.
func (w *wordVectors) tokens(s string) []int {
	var words []string
	var word strings.Builder
	flush := func() {
		if word.Len() > 0 {
			words = append(words, word.String())
			word.Reset()
		}
	}
	for _, r := range norm.NFD.String(strings.ToLower(s)) {
		switch {
		case r == 0 || r == unicode.ReplacementChar || unicode.Is(unicode.Mn, r):
		case unicode.IsSpace(r):
			flush()
		case unicode.In(r, unicode.Cc, unicode.Cf, unicode.Co, unicode.Cs):
		case isPunct(r) || isCJK(r):
			flush()
			words = append(words, string(r))
		default:
			word.WriteRune(r)
		}
	}
	flush()

	var ids []int
	for _, word := range words {
		ids = append(ids, w.pieces([]rune(word))...)
	}
	return ids
}

// pieces splits a word into the longest pieces that are in the vocabulary, or returns nil if it can't.
func (w *wordVectors) pieces(word []rune) []int {
	if len(word) > 100 {
		return nil
	}
	var ids []int
	for start := 0; start < len(word); {
		end, id, ok := len(word), 0, false
		for ; end > start; end-- {
			piece := string(word[start:end])
			if start > 0 {
				piece = "##" + piece
			}
			if id, ok = w.vocab[piece]; ok {
				break
			}
		}
		if !ok {
			return nil
		}
		ids = append(ids, id)
		start = end
	}
	return ids
}

func isPunct(r rune) bool {
	return (r >= '!' && r <= '/') || (r >= ':' && r <= '@') || (r >= '[' && r <= '`') || (r >= '{' && r <= '~') ||
		unicode.IsPunct(r)
}

func isCJK(r rune) bool {
	return (r >= 0x4E00 && r <= 0x9FFF) || (r >= 0x3400 && r <= 0x4DBF) || (r >= 0xF900 && r <= 0xFAFF) ||
		(r >= 0x20000 && r <= 0x2CEAF) || (r >= 0x2F800 && r <= 0x2FA1F)
}

// embed returns the text's vector with length 1, or nil if it has no known words.
func (w *wordVectors) embed(s string) []float32 {
	ids := w.tokens(s)
	v := make([]float32, w.dim)
	for _, id := range ids {
		for i, x := range w.table[id*w.dim : (id+1)*w.dim] {
			v[i] += x
		}
	}
	var sum float64
	for _, x := range v {
		sum += float64(x) * float64(x)
	}
	if sum == 0 {
		return nil
	}
	for i := range v {
		v[i] = float32(float64(v[i]) / math.Sqrt(sum))
	}
	return v
}

const numSimilar = 6

// features returns the paper's six similarity features, then the average vector of the first row, and that
// minus the average of the next three rows.
//
// The six are the mean, lowest and highest, over the columns, of how similar the first row's value is to
// the next three, and then the same for how similar those three are to each other. See van Renen et al.,
// section 2.3. The paper doesn't say what it does with blanks. Here they are left out.
func (w *wordVectors) features(rows [][]string) []float32 {
	rows = trimmed(rows[:min(len(rows), 4)])
	x := make([]float32, numSimilar+2*w.dim)
	var header, data []float32
	first, diff := x[numSimilar:numSimilar+w.dim], x[numSimilar+w.dim:]
	var nFirst, nBelow float32
	below := make([]float32, w.dim)
	for c := range rows[0] {
		vecs := make([][]float32, len(rows))
		for i, row := range rows {
			if c < len(row) && row[c] != "" {
				vecs[i] = w.embed(row[c])
			}
			if vecs[i] == nil {
				continue
			}
			if i == 0 {
				nFirst++
				add(first, vecs[i])
			} else {
				nBelow++
				add(below, vecs[i])
			}
		}
		var hs, ds []float32
		for i := range vecs {
			for j := i + 1; j < len(vecs); j++ {
				if vecs[i] == nil || vecs[j] == nil {
					continue
				}
				if i == 0 {
					hs = append(hs, dot(vecs[i], vecs[j]))
				} else {
					ds = append(ds, dot(vecs[i], vecs[j]))
				}
			}
		}
		if len(hs) > 0 && len(ds) > 0 {
			header, data = append(header, mean(hs)), append(data, mean(ds))
		}
	}
	for i := range first {
		first[i] /= max(nFirst, 1)
		diff[i] = first[i] - below[i]/max(nBelow, 1)
	}
	copy(x, append(meanMinMax(header), meanMinMax(data)...))
	return x
}

func add(sum, v []float32) {
	for i := range v {
		sum[i] += v[i]
	}
}

func dot(a, b []float32) (sum float32) {
	for i := range a {
		sum += a[i] * b[i]
	}
	return sum
}

func mean(v []float32) (sum float32) {
	for _, x := range v {
		sum += x
	}
	return sum / float32(len(v))
}

func meanMinMax(v []float32) []float32 {
	if len(v) == 0 {
		return []float32{0, 0, 0}
	}
	lo, hi := v[0], v[0]
	for _, x := range v {
		lo, hi = min(lo, x), max(hi, x)
	}
	return []float32{mean(v), lo, hi}
}
