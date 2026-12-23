package origen

import (
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"math/big"
	"sort"
)

const (
	EngineVersion = "origen-finite-search/0.1.0"
	EvidenceScope = "declared-finite-integer-grid-only"
)

type Status string

const (
	CounterexampleFound Status = "COUNTEREXAMPLE_FOUND"
	NoCounterexample    Status = "NO_COUNTEREXAMPLE_IN_DECLARED_SPACE"
	SearchIncomplete    Status = "SEARCH_INCOMPLETE"
)

type SearchResult struct {
	SchemaVersion  int              `json:"schema_version"`
	EngineVersion  string           `json:"engine_version"`
	Claim          string           `json:"claim"`
	ManifestSHA256 string           `json:"manifest_sha256"`
	EvidenceScope  string           `json:"evidence_scope"`
	Status         Status           `json:"status"`
	Evaluated      uint64           `json:"evaluated"`
	SpaceSize      string           `json:"space_size"`
	Witness        map[string]int64 `json:"witness,omitempty"`
}

func Search(input Manifest) (SearchResult, error) {
	if err := ValidateManifest(input); err != nil {
		return SearchResult{}, err
	}
	manifest := cloneManifest(input)
	if err := ValidateManifest(manifest); err != nil {
		return SearchResult{}, err
	}

	digest, err := ManifestDigest(manifest)
	if err != nil {
		return SearchResult{}, err
	}
	total := SpaceSize(manifest)
	result := SearchResult{
		SchemaVersion:  1,
		EngineVersion:  EngineVersion,
		Claim:          manifest.Claim,
		ManifestSHA256: digest,
		EvidenceScope:  EvidenceScope,
		Status:         SearchIncomplete,
		SpaceSize:      total.String(),
	}

	// Canonicalize traversal so an input permutation does not change which
	// assignments are visited before a bounded search stops.
	searchVariables := make([]Variable, len(manifest.Variables))
	for index, variable := range manifest.Variables {
		searchVariables[index] = Variable{Name: variable.Name, Values: append([]int64(nil), variable.Values...)}
		sort.Slice(searchVariables[index].Values, func(left, right int) bool {
			return searchVariables[index].Values[left] < searchVariables[index].Values[right]
		})
	}
	sort.Slice(searchVariables, func(left, right int) bool {
		return searchVariables[left].Name < searchVariables[right].Name
	})
	variableNames := make([]string, len(searchVariables))
	for index, variable := range searchVariables {
		variableNames[index] = variable.Name
	}

	assignment := make(map[string]int64, len(searchVariables))
	var witness map[string]int64
	var witnessNorm *big.Int
	var evaluated uint64
	var visit func(int) (bool, error)
	visit = func(index int) (bool, error) {
		if index == len(searchVariables) {
			if evaluated >= manifest.Budget {
				return false, nil
			}
			observed, err := evaluate(manifest.Assertion, assignment)
			if err != nil {
				return false, err
			}
			if observed.kind != booleanKind {
				return false, fmt.Errorf("validated assertion returned a non-boolean value")
			}
			evaluated++
			if !observed.boolean {
				candidateNorm := absoluteValueSum(assignment, variableNames)
				comparison := 0
				if witness != nil {
					comparison = candidateNorm.Cmp(witnessNorm)
				}
				if witness == nil || comparison < 0 ||
					(comparison == 0 && lexicographicallyLess(assignment, witness, variableNames)) {
					witness = cloneAssignment(assignment)
					witnessNorm = candidateNorm
				}
			}
			return true, nil
		}

		variable := searchVariables[index]
		for _, value := range variable.Values {
			assignment[variable.Name] = value
			continueSearch, err := visit(index + 1)
			if err != nil || !continueSearch {
				return false, err
			}
		}
		delete(assignment, variable.Name)
		return true, nil
	}

	if _, err := visit(0); err != nil {
		return SearchResult{}, err
	}
	result.Evaluated = evaluated
	complete := new(big.Int).SetUint64(evaluated).Cmp(total) == 0
	if complete && witness != nil {
		result.Status = CounterexampleFound
		result.Witness = witness
	} else if complete {
		result.Status = NoCounterexample
	} else {
		result.Status = SearchIncomplete
		if witness != nil {
			result.Witness = witness
		}
	}
	return result, nil
}

func absoluteValueSum(assignment map[string]int64, variableNames []string) *big.Int {
	sum := new(big.Int)
	var absolute big.Int
	for _, name := range variableNames {
		absolute.SetInt64(assignment[name])
		absolute.Abs(&absolute)
		sum.Add(sum, &absolute)
	}
	return sum
}

func lexicographicallyLess(left, right map[string]int64, variableNames []string) bool {
	for _, name := range variableNames {
		if left[name] != right[name] {
			return left[name] < right[name]
		}
	}
	return false
}

// ManifestDigest hashes the normalized, versioned manifest representation.
func ManifestDigest(manifest Manifest) (string, error) {
	encoded, err := json.Marshal(manifest)
	if err != nil {
		return "", fmt.Errorf("encode manifest: %w", err)
	}
	digest := sha256.Sum256(encoded)
	return hex.EncodeToString(digest[:]), nil
}

func cloneManifest(manifest Manifest) Manifest {
	cloned := Manifest{
		Version:   manifest.Version,
		Claim:     manifest.Claim,
		Budget:    manifest.Budget,
		Variables: make([]Variable, len(manifest.Variables)),
		Assertion: cloneExpr(manifest.Assertion),
	}
	for index, variable := range manifest.Variables {
		cloned.Variables[index] = Variable{
			Name:   variable.Name,
			Values: append([]int64(nil), variable.Values...),
		}
	}
	return cloned
}

func cloneExpr(expression Expr) Expr {
	cloned := Expr{Op: expression.Op, Name: expression.Name}
	if expression.Value != nil {
		value := *expression.Value
		cloned.Value = &value
	}
	if expression.Args != nil {
		cloned.Args = make([]Expr, len(expression.Args))
		for index, argument := range expression.Args {
			cloned.Args[index] = cloneExpr(argument)
		}
	}
	return cloned
}

func cloneAssignment(assignment map[string]int64) map[string]int64 {
	cloned := make(map[string]int64, len(assignment))
	for name, value := range assignment {
		cloned[name] = value
	}
	return cloned
}
