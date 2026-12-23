package origen

import (
	"encoding/json"
	"testing"
)

func TestVariableRejectsNullValue(t *testing.T) {
	var v Variable
	if err := json.Unmarshal([]byte(`{"name":"x","values":[5,null]}`), &v); err == nil {
		t.Fatalf("null dans values devrait être refusé, obtenu %v", v.Values)
	}
	if err := json.Unmarshal([]byte(`{"name":"x","values":[5,6]}`), &v); err != nil {
		t.Fatalf("valeurs entières valides refusées : %v", err)
	}
}
