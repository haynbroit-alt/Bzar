package main

import (
	"encoding/json"
	"fmt"
	"io"
	"os"

	"origen/internal/origen"
)

func main() {
	os.Exit(run(os.Args[1:], os.Stdout, os.Stderr))
}

func run(args []string, stdout, stderr io.Writer) int {
	if len(args) == 0 {
		printUsage(stderr)
		return 2
	}
	switch args[0] {
	case "check":
		if len(args) != 2 {
			printUsage(stderr)
			return 2
		}
		manifest, err := readManifest(args[1])
		if err != nil {
			fmt.Fprintln(stderr, err)
			return 2
		}
		result, err := origen.Search(manifest)
		if err != nil {
			fmt.Fprintln(stderr, err)
			return 2
		}
		if err := writeJSON(stdout, result); err != nil {
			fmt.Fprintln(stderr, err)
			return 2
		}
		return 0
	case "verify":
		if len(args) != 3 {
			printUsage(stderr)
			return 2
		}
		manifest, err := readManifest(args[1])
		if err != nil {
			fmt.Fprintln(stderr, err)
			return 2
		}
		resultBytes, err := readBounded(args[2])
		if err != nil {
			fmt.Fprintf(stderr, "read result: %v\n", err)
			return 2
		}
		result, err := origen.DecodeResult(resultBytes)
		if err != nil {
			fmt.Fprintln(stderr, err)
			return 2
		}
		verification, err := origen.Verify(manifest, result)
		if err != nil {
			fmt.Fprintln(stderr, err)
			return 1
		}
		if err := writeJSON(stdout, verification); err != nil {
			fmt.Fprintln(stderr, err)
			return 2
		}
		return 0
	case "help", "-h", "--help":
		printUsage(stdout)
		return 0
	default:
		fmt.Fprintf(stderr, "unknown command %q\n", args[0])
		printUsage(stderr)
		return 2
	}
}

func readManifest(path string) (origen.Manifest, error) {
	data, err := readBounded(path)
	if err != nil {
		return origen.Manifest{}, fmt.Errorf("read manifest: %w", err)
	}
	return origen.DecodeManifest(data)
}

func readBounded(path string) ([]byte, error) {
	file, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer file.Close()
	data, err := io.ReadAll(io.LimitReader(file, origen.MaxManifestBytes+1))
	if err != nil {
		return nil, err
	}
	if len(data) > origen.MaxManifestBytes {
		return nil, fmt.Errorf("input exceeds %d bytes", origen.MaxManifestBytes)
	}
	return data, nil
}

func writeJSON(writer io.Writer, value any) error {
	encoder := json.NewEncoder(writer)
	encoder.SetIndent("", "  ")
	if err := encoder.Encode(value); err != nil {
		return fmt.Errorf("write JSON: %w", err)
	}
	return nil
}

func printUsage(writer io.Writer) {
	fmt.Fprintln(writer, "ORIGEN — finite-domain counterexample search")
	fmt.Fprintln(writer, "  origen check <manifest.json>")
	fmt.Fprintln(writer, "  origen verify <manifest.json> <result.json>")
}
