package origen

import (
	"bytes"
	"encoding/json"
	"errors"
)

func (manifest *Manifest) UnmarshalJSON(data []byte) error {
	type plain Manifest
	var decoded plain
	allowed := map[string]struct{}{
		"version":   {},
		"claim":     {},
		"variables": {},
		"assertion": {},
		"budget":    {},
	}
	if err := decodeExactObject(data, allowed, &decoded); err != nil {
		return err
	}
	*manifest = Manifest(decoded)
	return nil
}

func (variable *Variable) UnmarshalJSON(data []byte) error {
	type plain Variable
	var decoded plain
	allowed := map[string]struct{}{
		"name":   {},
		"values": {},
	}
	if err := decodeExactObject(data, allowed, &decoded); err != nil {
		return err
	}
	// encoding/json lit silencieusement null comme 0 dans un []int64 : on le refuse.
	var raw struct {
		Values []json.RawMessage `json:"values"`
	}
	if err := json.Unmarshal(data, &raw); err == nil {
		for _, v := range raw.Values {
			if bytes.Equal(bytes.TrimSpace(v), []byte("null")) {
				return errors.New("variable values must be integers, not null")
			}
		}
	}
	*variable = Variable(decoded)
	return nil
}

var _ json.Unmarshaler = (*Manifest)(nil)
var _ json.Unmarshaler = (*Variable)(nil)
