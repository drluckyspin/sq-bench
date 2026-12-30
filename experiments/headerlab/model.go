package main

import (
	"encoding/json"
	"fmt"
	"math"
	"os"
)

// model is a logistic regression with a weight for every feature, or a set of small decision trees.
// ../train.py writes it.
type model struct {
	// Name is the candidate's name in the results.
	Name string `json:"name"`
	// Features lists the feature sets that Weights covers, in order.
	Features []string `json:"features"`
	// Always makes the model decide every file. If not, it gets only text tables that the rule can't tell.
	Always bool `json:"always,omitempty"`
	// Keep lists the parts of the rule that a model with Always leaves alone, because they're hardly ever wrong.
	Keep []stage `json:"keep,omitempty"`
	// Names are words that column names often have, for the features "names".
	Names []string `json:"names,omitempty"`
	names map[string]bool
	// Threshold is the lowest score that means a header.
	Threshold float32   `json:"threshold"`
	Bias      float32   `json:"bias"`
	Weights   []float32 `json:"weights,omitempty"`
	// Trees each add the value of the leaf that they reach. Their first node is the root.
	Trees [][]node `json:"trees,omitempty"`
}

// node is a leaf if Left is 0. If not, it goes to Left when the feature is at most Limit.
type node struct {
	Feature int     `json:"f,omitempty"`
	Limit   float64 `json:"t,omitempty"`
	Left    int     `json:"l,omitempty"`
	Right   int     `json:"r,omitempty"`
	Value   float64 `json:"v,omitempty"`
}

func loadModel(path string) (*model, error) {
	b, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	m := &model{}
	if err = json.Unmarshal(b, m); err != nil {
		return nil, fmt.Errorf("%s: %w", path, err)
	}
	m.names = wordSet(m.Names)
	return m, nil
}

// score returns how likely it is that the first row is a header, from 0 to 1.
func (m *model) score(rows [][]string, st stage, words *wordVectors) (float32, error) {
	x, err := features(m.Features, rows, st, words, []map[string]bool{m.names})
	if err != nil {
		return 0, err
	}
	if len(m.Trees) == 0 && len(x) != len(m.Weights) {
		return 0, fmt.Errorf("model %s has %d weights for %d features", m.Name, len(m.Weights), len(x))
	}
	sum := float64(m.Bias)
	for i, w := range m.Weights {
		sum += float64(x[i]) * float64(w)
	}
	for _, tree := range m.Trees {
		n := tree[0]
		for n.Left != 0 {
			if float64(x[n.Feature]) <= n.Limit {
				n = tree[n.Left]
			} else {
				n = tree[n.Right]
			}
		}
		sum += n.Value
	}
	return float32(1 / (1 + math.Exp(-sum))), nil
}

// features computes sets of features:
//   - shape: lengths, digits, capitals and repetition, see shapeFeatures
//   - letters: hashed letter patterns, see letterFeatures
//   - similar: the paper's six similarities, from word vectors
//   - vectors: the word vectors themselves, averaged
//   - stage: which part of the rule decided
//   - names: how many values are made of words that column names often have, for each list of words
//   - sq: what sq's model gets: shape without the number of rows, and the stages in sqStages
func features(sets []string, rows [][]string, st stage, words *wordVectors,
	names []map[string]bool,
) ([]float32, error) {
	var x, vec []float32
	for _, set := range sets {
		switch set {
		case "shape":
			x = append(x, shapeFeatures(rows)...)
		case "letters":
			x = append(x, letterFeatures(rows)...)
		case "stage":
			x = append(x, stageFeatures(stages[:], st)...)
		case "names":
			for _, list := range names {
				x = append(x, nameFeatures(rows, list)...)
			}
		case "sq":
			x = append(x, shapeFeatures(rows)[:numShape-1]...)
			x = append(x, stageFeatures(sqStages[:], st)...)
		case "similar", "vectors":
			if words == nil {
				return nil, fmt.Errorf("features %q need -vectors", set)
			}
			if vec == nil {
				vec = words.features(rows)
			}
			if set == "similar" {
				x = append(x, vec[:numSimilar]...)
			} else {
				x = append(x, vec[numSimilar:]...)
			}
		default:
			return nil, fmt.Errorf("no features called %q", set)
		}
	}
	return x, nil
}

func stageFeatures(all []stage, st stage) []float32 {
	x := make([]float32, len(all))
	for i, s := range all {
		if s == st {
			x[i] = 1
		}
	}
	return x
}
