package origen

import (
	"encoding/json"
	"strings"
	"testing"
)

func TestDirectUnmarshalRejectsDuplicateKeys(t *testing.T) {
	cases := map[string]struct {
		input  string
		target any
	}{
		"Manifest":     {input: `{"version":1,"version":1}`, target: &Manifest{}},
		"Variable":     {input: `{"name":"x","name":"y","values":[0]}`, target: &Variable{}},
		"Expr":         {input: `{"op":"var","name":"x","name":"y"}`, target: &Expr{}},
		"SearchResult": {input: `{"schema_version":1,"schema_version":1}`, target: &SearchResult{}},
	}
	for name, test := range cases {
		t.Run(name, func(t *testing.T) {
			if err := json.Unmarshal([]byte(test.input), test.target); err == nil {
				t.Fatalf("duplicate JSON key was accepted: %s", test.input)
			}
		})
	}
}

func TestDirectManifestUnmarshalRejectsNestedDuplicateKeys(t *testing.T) {
	input := `{"version":1,"claim":"x is non-negative","variables":[{"name":"x","values":[0]}],"assertion":{"op":"gte","args":[{"op":"var","name":"x","name":"x"},{"op":"const","value":0}]},"budget":1}`
	var manifest Manifest
	if err := json.Unmarshal([]byte(input), &manifest); err == nil {
		t.Fatal("nested duplicate JSON key was accepted")
	}
}

func TestStrictDecoderRejectsDuplicateKeys(t *testing.T) {
	valid := `{"version":1,"claim":"x is non-negative","variables":[{"name":"x","values":[0]}],"assertion":{"op":"gte","args":[{"op":"var","name":"x"},{"op":"const","value":0}]},"budget":1}`
	cases := map[string]string{
		"root key":              strings.Replace(valid, `"version":1`, `"version":1,"version":1`, 1),
		"nested expression key": strings.Replace(valid, `"name":"x"`, `"name":"x","name":"x"`, 1),
		"trailing object":       valid + ` {}`,
	}
	for name, input := range cases {
		t.Run(name, func(t *testing.T) {
			if _, err := DecodeManifest([]byte(input)); err == nil {
				t.Fatal("ambiguous JSON was accepted")
			}
		})
	}
}

func TestStrictDecoderBoundsJSONNesting(t *testing.T) {
	prefix := `{"version":1,"claim":"x is non-negative","variables":[{"name":"x","values":[0]}],"assertion":{"op":"gte","args":[{"op":"var","name":"x"},{"op":"const","value":0}]},"budget":1,"extra":`
	deep := strings.Repeat("[", maxJSONNesting+2) + `0` + strings.Repeat("]", maxJSONNesting+2)
	if _, err := DecodeManifest([]byte(prefix + deep + `}`)); err == nil {
		t.Fatal("excessively nested JSON was accepted")
	}
}
