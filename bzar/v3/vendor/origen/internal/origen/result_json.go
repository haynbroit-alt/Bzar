package origen

import "encoding/json"

func (result *SearchResult) UnmarshalJSON(data []byte) error {
	type plain SearchResult
	var decoded plain
	allowed := map[string]struct{}{
		"schema_version":  {},
		"engine_version":  {},
		"claim":           {},
		"manifest_sha256": {},
		"evidence_scope":  {},
		"status":          {},
		"evaluated":       {},
		"space_size":      {},
		"witness":         {},
	}
	if err := decodeExactObject(data, allowed, &decoded); err != nil {
		return err
	}
	*result = SearchResult(decoded)
	return nil
}

var _ json.Unmarshaler = (*SearchResult)(nil)
