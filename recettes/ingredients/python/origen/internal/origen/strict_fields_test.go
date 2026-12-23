package origen

import (
	"encoding/json"
	"strings"
	"testing"
)

func TestManifestFieldsAreCaseSensitive(t *testing.T) {
	valid := `{"version":1,"claim":"x is non-negative","variables":[{"name":"x","values":[0]}],"assertion":{"op":"gte","args":[{"op":"var","name":"x"},{"op":"const","value":0}]},"budget":1}`
	for name, input := range map[string]string{
		"root field":     strings.Replace(valid, `"version":1`, `"Version":1`, 1),
		"variable field": strings.Replace(valid, `"name":"x"`, `"Name":"x"`, 1),
	} {
		t.Run(name, func(t *testing.T) {
			if _, err := DecodeManifest([]byte(input)); err == nil {
				t.Fatal("incorrectly cased field was accepted")
			}
		})
	}
}

func TestResultFieldsAreCaseSensitive(t *testing.T) {
	result, err := Search(simpleManifest(3))
	if err != nil {
		t.Fatal(err)
	}
	encoded, err := json.Marshal(result)
	if err != nil {
		t.Fatal(err)
	}
	wrongCase := strings.Replace(string(encoded), `"status"`, `"STATUS"`, 1)
	if _, err := DecodeResult([]byte(wrongCase)); err == nil {
		t.Fatal("incorrectly cased result field was accepted")
	}
}
