package main

import (
	"bytes"
	"os"
	"path/filepath"
	"testing"

	"origen/internal/origen"
)

func TestCheckAndVerifyCLI(t *testing.T) {
	manifestPath := filepath.Join("..", "..", "examples", "decreasing-addition.json")
	var resultOutput bytes.Buffer
	var errorOutput bytes.Buffer
	if code := run([]string{"check", manifestPath}, &resultOutput, &errorOutput); code != 0 {
		t.Fatalf("check failed with %d: %s", code, errorOutput.String())
	}
	result, err := origen.DecodeResult(resultOutput.Bytes())
	if err != nil {
		t.Fatal(err)
	}
	if result.Status != origen.CounterexampleFound {
		t.Fatalf("unexpected status: %s", result.Status)
	}

	resultPath := filepath.Join(t.TempDir(), "result.json")
	if err := os.WriteFile(resultPath, resultOutput.Bytes(), 0o600); err != nil {
		t.Fatal(err)
	}
	var verifyOutput bytes.Buffer
	errorOutput.Reset()
	if code := run([]string{"verify", manifestPath, resultPath}, &verifyOutput, &errorOutput); code != 0 {
		t.Fatalf("verify failed with %d: %s", code, errorOutput.String())
	}
}

func TestCLIRejectsWrongUsageAndMissingManifest(t *testing.T) {
	var stdout bytes.Buffer
	var stderr bytes.Buffer
	if code := run([]string{"check"}, &stdout, &stderr); code != 2 {
		t.Fatalf("wrong usage returned %d, want 2", code)
	}
	stderr.Reset()
	if code := run([]string{"check", filepath.Join(t.TempDir(), "missing.json")}, &stdout, &stderr); code != 2 {
		t.Fatalf("missing input returned %d, want 2", code)
	}
}
