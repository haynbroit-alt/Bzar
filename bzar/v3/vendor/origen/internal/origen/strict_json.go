package origen

import (
	"encoding/json"
	"fmt"
)

func decodeExactObject(data []byte, allowed map[string]struct{}, target any) error {
	if err := rejectDuplicateJSONKeys(data); err != nil {
		return err
	}
	var fields map[string]json.RawMessage
	if err := json.Unmarshal(data, &fields); err != nil {
		return err
	}
	if fields == nil {
		return fmt.Errorf("expected a JSON object")
	}
	for name := range fields {
		if _, ok := allowed[name]; !ok {
			return fmt.Errorf("unknown or incorrectly cased field %q", name)
		}
	}
	return json.Unmarshal(data, target)
}
