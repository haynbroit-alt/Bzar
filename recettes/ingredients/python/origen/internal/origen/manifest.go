package origen

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"math/big"
	"regexp"
	"strings"
)

const (
	MaxManifestBytes   = 1 << 20
	MaxVariables       = 32
	MaxValuesPerVar    = 128
	MaxExpressionNodes = 256
	MaxExpressionDepth = 32
	MaxEvaluations     = 1_000_000
)

var identifierPattern = regexp.MustCompile(`^[a-z][a-z0-9_]{0,31}$`)

type Manifest struct {
	Version   int        `json:"version"`
	Claim     string     `json:"claim"`
	Variables []Variable `json:"variables"`
	Assertion Expr       `json:"assertion"`
	Budget    uint64     `json:"budget"`
}

type Variable struct {
	Name   string  `json:"name"`
	Values []int64 `json:"values"`
}

// DecodeManifest accepts one bounded JSON object and rejects unknown fields,
// trailing values, invalid types, and manifests outside the resource envelope.
func DecodeManifest(data []byte) (Manifest, error) {
	if len(data) > MaxManifestBytes {
		return Manifest{}, fmt.Errorf("manifest exceeds %d bytes", MaxManifestBytes)
	}
	var manifest Manifest
	if err := decodeStrict(data, &manifest); err != nil {
		return Manifest{}, fmt.Errorf("decode manifest: %w", err)
	}
	if err := ValidateManifest(manifest); err != nil {
		return Manifest{}, err
	}
	return manifest, nil
}

func decodeStrict(data []byte, target any) error {
	if err := rejectDuplicateJSONKeys(data); err != nil {
		return fmt.Errorf("invalid JSON structure: %w", err)
	}
	decoder := json.NewDecoder(bytes.NewReader(data))
	decoder.DisallowUnknownFields()
	if err := decoder.Decode(target); err != nil {
		return err
	}
	var extra any
	if err := decoder.Decode(&extra); !errors.Is(err, io.EOF) {
		if err == nil {
			return fmt.Errorf("multiple JSON values are not allowed")
		}
		return err
	}
	return nil
}

func ValidateManifest(manifest Manifest) error {
	if manifest.Version != 1 {
		return fmt.Errorf("version must be 1")
	}
	if strings.TrimSpace(manifest.Claim) == "" || len(manifest.Claim) > 240 {
		return fmt.Errorf("claim must contain 1 to 240 non-whitespace bytes")
	}
	if len(manifest.Variables) == 0 || len(manifest.Variables) > MaxVariables {
		return fmt.Errorf("variables must contain between 1 and %d entries", MaxVariables)
	}
	if manifest.Budget == 0 || manifest.Budget > MaxEvaluations {
		return fmt.Errorf("budget must be between 1 and %d evaluations", MaxEvaluations)
	}

	variables := make(map[string]struct{}, len(manifest.Variables))
	for index, variable := range manifest.Variables {
		if !identifierPattern.MatchString(variable.Name) {
			return fmt.Errorf("variable %d has an invalid name", index)
		}
		if _, exists := variables[variable.Name]; exists {
			return fmt.Errorf("duplicate variable %q", variable.Name)
		}
		variables[variable.Name] = struct{}{}
		if len(variable.Values) == 0 || len(variable.Values) > MaxValuesPerVar {
			return fmt.Errorf("variable %q must have between 1 and %d values", variable.Name, MaxValuesPerVar)
		}
		seen := make(map[int64]struct{}, len(variable.Values))
		for _, value := range variable.Values {
			if _, exists := seen[value]; exists {
				return fmt.Errorf("variable %q has duplicate value %d", variable.Name, value)
			}
			seen[value] = struct{}{}
		}
	}

	visited := 0
	kind, err := inferExprType(manifest.Assertion, variables, 1, &visited)
	if err != nil {
		return fmt.Errorf("invalid assertion: %w", err)
	}
	if kind != booleanKind {
		return fmt.Errorf("assertion must evaluate to a boolean")
	}
	return nil
}

// SpaceSize returns the exact Cartesian-product size without integer overflow.
func SpaceSize(manifest Manifest) *big.Int {
	size := big.NewInt(1)
	for _, variable := range manifest.Variables {
		size.Mul(size, big.NewInt(int64(len(variable.Values))))
	}
	return size
}
