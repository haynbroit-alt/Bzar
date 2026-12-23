package origen

import (
	"encoding/json"
	"fmt"
)

type Verification struct {
	Verified       bool   `json:"verified"`
	Status         Status `json:"status"`
	Evaluated      uint64 `json:"evaluated"`
	ManifestSHA256 string `json:"manifest_sha256"`
}

// DecodeResult parses one strict, bounded result object.
func DecodeResult(data []byte) (SearchResult, error) {
	if len(data) > MaxManifestBytes {
		return SearchResult{}, fmt.Errorf("result exceeds %d bytes", MaxManifestBytes)
	}
	var result SearchResult
	if err := decodeStrict(data, &result); err != nil {
		return SearchResult{}, fmt.Errorf("decode result: %w", err)
	}
	if result.SchemaVersion != 1 || result.EngineVersion == "" || result.Claim == "" || result.ManifestSHA256 == "" || result.EvidenceScope == "" || result.SpaceSize == "" {
		return SearchResult{}, fmt.Errorf("result is missing required metadata")
	}
	return result, nil
}

// Verify independently reruns the bounded deterministic search and compares
// every result field. It confirms local reproducibility, not external authorship.
func Verify(manifest Manifest, supplied SearchResult) (Verification, error) {
	expected, err := Search(manifest)
	if err != nil {
		return Verification{}, err
	}
	expectedJSON, err := json.Marshal(expected)
	if err != nil {
		return Verification{}, fmt.Errorf("encode expected result: %w", err)
	}
	suppliedJSON, err := json.Marshal(supplied)
	if err != nil {
		return Verification{}, fmt.Errorf("encode supplied result: %w", err)
	}
	if string(expectedJSON) != string(suppliedJSON) {
		return Verification{}, fmt.Errorf("result does not match a fresh search")
	}
	return Verification{
		Verified:       expected.Status != SearchIncomplete,
		Status:         expected.Status,
		Evaluated:      expected.Evaluated,
		ManifestSHA256: expected.ManifestSHA256,
	}, nil
}
