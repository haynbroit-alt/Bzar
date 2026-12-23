package origen

import (
	"bytes"
	"encoding/json"
	"fmt"
)

func (expression *Expr) UnmarshalJSON(data []byte) error {
	if err := rejectDuplicateJSONKeys(data); err != nil {
		return err
	}
	var fields map[string]json.RawMessage
	if err := json.Unmarshal(data, &fields); err != nil {
		return err
	}
	if fields == nil {
		return fmt.Errorf("expression must be a JSON object")
	}
	for name := range fields {
		if name != "op" && name != "name" && name != "value" && name != "args" {
			return fmt.Errorf("unknown expression field %q", name)
		}
	}

	opRaw, exists := fields["op"]
	if !exists || isJSONNull(opRaw) {
		return fmt.Errorf("expression requires a non-null op")
	}
	var op string
	if err := json.Unmarshal(opRaw, &op); err != nil || op == "" {
		return fmt.Errorf("expression op must be a non-empty string")
	}

	decoded := Expr{Op: op, decoded: true}
	if raw, ok := fields["name"]; ok {
		if isJSONNull(raw) {
			return fmt.Errorf("expression name cannot be null")
		}
		if err := json.Unmarshal(raw, &decoded.Name); err != nil {
			return fmt.Errorf("expression name must be a string: %w", err)
		}
		decoded.hasName = true
	}
	if raw, ok := fields["value"]; ok {
		if isJSONNull(raw) {
			return fmt.Errorf("expression value cannot be null")
		}
		var value int64
		if err := json.Unmarshal(raw, &value); err != nil {
			return fmt.Errorf("expression value must be a signed 64-bit integer: %w", err)
		}
		decoded.Value = &value
		decoded.hasValue = true
	}
	if raw, ok := fields["args"]; ok {
		if isJSONNull(raw) {
			return fmt.Errorf("expression args cannot be null")
		}
		if err := json.Unmarshal(raw, &decoded.Args); err != nil {
			return fmt.Errorf("expression args must be an array: %w", err)
		}
		decoded.hasArgs = true
	}
	*expression = decoded
	return nil
}

func (expression Expr) validateJSONShape() error {
	if !expression.decoded {
		return nil
	}
	switch expression.Op {
	case "var":
		if !expression.hasName || expression.hasValue || expression.hasArgs {
			return fmt.Errorf("var expression requires only name")
		}
	case "const":
		if expression.hasName || !expression.hasValue || expression.hasArgs {
			return fmt.Errorf("const expression requires only value")
		}
	default:
		if expression.hasName || expression.hasValue || !expression.hasArgs {
			return fmt.Errorf("operator %q requires only args", expression.Op)
		}
	}
	return nil
}

func isJSONNull(raw json.RawMessage) bool {
	return bytes.Equal(bytes.TrimSpace(raw), []byte("null"))
}
