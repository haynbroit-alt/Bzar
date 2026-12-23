package origen

import "testing"

func TestJSONExpressionsRejectNullAndUnusedFields(t *testing.T) {
	prefix := `{"version":1,"claim":"x is non-negative","variables":[{"name":"x","values":[0]}],"assertion":`
	suffix := `,"budget":1}`
	invalidExpressions := map[string]string{
		"null value":        `{"op":"var","name":"x","value":null}`,
		"empty args on var": `{"op":"var","name":"x","args":[]}`,
		"null args":         `{"op":"eq","args":null}`,
		"empty name on op":  `{"op":"eq","args":[{"op":"var","name":"x"},{"op":"const","value":0}],"name":""}`,
		"float constant":    `{"op":"const","value":1.0}`,
	}
	for name, expression := range invalidExpressions {
		t.Run(name, func(t *testing.T) {
			input := prefix + expression + suffix
			if _, err := DecodeManifest([]byte(input)); err == nil {
				t.Fatalf("invalid expression accepted: %s", expression)
			}
		})
	}
}
