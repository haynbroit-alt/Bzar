package origen_test

import (
	"encoding/json"
	"fmt"
	"math/big"
	"math/rand"
	"sort"
	"strconv"
	"testing"

	"origen/internal/origen"
)

// Keep this seed and generator stable: a failure reports the exact generated
// manifest as well as its index, so every case can be replayed locally.
const (
	oracleSeed  int64 = 0x4f524947454e
	oracleCases       = 1200
)

// These reference-only types deliberately do not reuse ORIGEN's AST or search
// helpers. The generator constructs well-formed expressions directly; the
// reference evaluator below implements their semantics independently.
type referenceManifest struct {
	claim     string
	variables []referenceVariable
	assertion referenceExpr
	budget    uint64
}

type referenceVariable struct {
	name   string
	values []int64
}

type referenceExpr struct {
	op    string
	name  string
	value int64
	args  []referenceExpr
}

type referenceResult struct {
	status    string
	evaluated uint64
	space     uint64
	witness   map[string]int64
}

func TestIndependentSeededOracleAgainstSearch(t *testing.T) {
	rng := rand.New(rand.NewSource(oracleSeed))
	seenStatuses := make(map[string]bool)
	seenOperators := make(map[string]bool)

	for index := 0; index < oracleCases; index++ {
		reference := generateReferenceManifest(rng, index)
		input := toProductionManifest(reference)
		want := runReferenceSearch(reference)
		got, err := origen.Search(input)
		if err != nil {
			t.Fatalf("seed=%#x case=%d: production search rejected generated manifest: %v\nmanifest=%s",
				oracleSeed, index, err, reproduceManifest(t, input))
		}

		if string(got.Status) != want.status {
			t.Fatalf("seed=%#x case=%d: status=%q, want %q\nmanifest=%s",
				oracleSeed, index, got.Status, want.status, reproduceManifest(t, input))
		}
		if got.Evaluated != want.evaluated {
			t.Fatalf("seed=%#x case=%d: evaluated=%d, want %d (budget=%d)\nmanifest=%s",
				oracleSeed, index, got.Evaluated, want.evaluated, reference.budget, reproduceManifest(t, input))
		}
		if got.SpaceSize != strconv.FormatUint(want.space, 10) {
			t.Fatalf("seed=%#x case=%d: space_size=%q, want %d\nmanifest=%s",
				oracleSeed, index, got.SpaceSize, want.space, reproduceManifest(t, input))
		}
		if !sameAssignment(got.Witness, want.witness) {
			t.Fatalf("seed=%#x case=%d: witness=%v, want independently minimal witness %v\nmanifest=%s",
				oracleSeed, index, got.Witness, want.witness, reproduceManifest(t, input))
		}
		seenStatuses[string(got.Status)] = true
		collectReferenceOperators(reference.assertion, seenOperators)

		// Verify is exercised only at the system-under-test boundary. Its
		// expected fields come from the independent enumeration above.
		verification, err := origen.Verify(input, got)
		if err != nil {
			t.Fatalf("seed=%#x case=%d: Verify rejected the search result: %v\nmanifest=%s",
				oracleSeed, index, err, reproduceManifest(t, input))
		}
		wantVerified := want.evaluated == want.space
		if verification.Verified != wantVerified ||
			string(verification.Status) != want.status ||
			verification.Evaluated != want.evaluated ||
			verification.ManifestSHA256 != got.ManifestSHA256 {
			t.Fatalf("seed=%#x case=%d: Verify returned %+v; expected verified=%t, status=%s, evaluated=%d, digest=%s",
				oracleSeed, index, verification, wantVerified, want.status, want.evaluated, got.ManifestSHA256)
		}

		// A changed work count must not be accepted as a replay of the result.
		tampered := got
		tampered.Evaluated++
		if _, err := origen.Verify(input, tampered); err == nil {
			t.Fatalf("seed=%#x case=%d: Verify accepted a result with a tampered evaluation count\nmanifest=%s",
				oracleSeed, index, reproduceManifest(t, input))
		}

		// A changed or injected witness must not be accepted as the search result.
		tamperedWitness := got
		tamperedWitness.Witness = make(map[string]int64, len(got.Witness))
		for name, value := range got.Witness {
			tamperedWitness.Witness[name] = value
		}
		if len(tamperedWitness.Witness) == 0 {
			for _, variable := range input.Variables {
				tamperedWitness.Witness[variable.Name] = variable.Values[0]
			}
		} else {
			for _, variable := range input.Variables {
				if value, exists := tamperedWitness.Witness[variable.Name]; exists {
					for _, candidate := range variable.Values {
						if candidate != value {
							tamperedWitness.Witness[variable.Name] = candidate
							break
						}
					}
					break
				}
			}
		}
		if _, err := origen.Verify(input, tamperedWitness); err == nil {
			t.Fatalf("seed=%#x case=%d: Verify accepted a result with a changed witness\nmanifest=%s",
				oracleSeed, index, reproduceManifest(t, input))
		}

		// A changed status must not be accepted as the search result.
		tamperedStatus := got
		if got.Status == origen.CounterexampleFound {
			tamperedStatus.Status = origen.NoCounterexample
		} else {
			tamperedStatus.Status = origen.CounterexampleFound
		}
		if _, err := origen.Verify(input, tamperedStatus); err == nil {
			t.Fatalf("seed=%#x case=%d: Verify accepted a result with a tampered status\nmanifest=%s",
				oracleSeed, index, reproduceManifest(t, input))
		}
	}

	for _, status := range []string{
		string(origen.CounterexampleFound),
		string(origen.NoCounterexample),
		string(origen.SearchIncomplete),
	} {
		if !seenStatuses[status] {
			t.Fatalf("seed=%#x: generated cases did not exercise status %s", oracleSeed, status)
		}
	}
	for _, operator := range []string{
		"var", "const", "add", "mul", "sub", "min", "max",
		"eq", "ne", "lt", "lte", "gt", "gte", "and", "or", "not", "implies",
	} {
		if !seenOperators[operator] {
			t.Fatalf("seed=%#x: generated expressions did not exercise operator %q", oracleSeed, operator)
		}
	}
	t.Logf("independent oracle checked %d manifests (seed %#x); statuses=%v", oracleCases, oracleSeed, seenStatuses)
}

func generateReferenceManifest(rng *rand.Rand, index int) referenceManifest {
	count := 1 + rng.Intn(3)
	variables := make([]referenceVariable, 0, count)
	for variableIndex := 0; variableIndex < count; variableIndex++ {
		name := fmt.Sprintf("v%d", variableIndex)
		var values []int64
		if variableIndex == 0 && index%37 == 0 {
			// Exercise absolute-value minimization at the signed 64-bit edge.
			values = []int64{-1 << 63, -1, 0, 1, 1<<63 - 1}
		} else {
			pool := []int64{-4, -3, -2, -1, 0, 1, 2, 3, 4}
			permutation := rng.Perm(len(pool))
			length := 2 + rng.Intn(3)
			values = make([]int64, length)
			for valueIndex := range values {
				values[valueIndex] = pool[permutation[valueIndex]]
			}
		}
		// Input order is intentionally noisy; the contract's canonical traversal
		// must not depend on either variable order or value order.
		for left := len(values) - 1; left > 0; left-- {
			right := rng.Intn(left + 1)
			values[left], values[right] = values[right], values[left]
		}
		variables = append(variables, referenceVariable{name: name, values: values})
	}
	for left := len(variables) - 1; left > 0; left-- {
		right := rng.Intn(left + 1)
		variables[left], variables[right] = variables[right], variables[left]
	}

	names := make([]string, len(variables))
	for i, variable := range variables {
		names[i] = variable.name
	}
	assertion := generateReferenceAssertion(rng, names, index)
	space := referenceSpaceSize(variables)
	var budget uint64
	switch index % 4 {
	case 0, 2:
		budget = space
	case 1:
		budget = 1 + uint64(rng.Intn(int(space-1)))
	default:
		budget = space + uint64(1+rng.Intn(4))
	}
	return referenceManifest{
		claim:     fmt.Sprintf("seeded oracle case %d", index),
		variables: variables,
		assertion: assertion,
		budget:    budget,
	}
}

func generateReferenceAssertion(rng *rand.Rand, names []string, index int) referenceExpr {
	rootOperators := []string{"eq", "ne", "lt", "lte", "gt", "gte", "and", "or", "not", "implies"}
	operator := rootOperators[index%len(rootOperators)]
	// These deterministic anchors guarantee complete positive and negative
	// outcomes as well as budget-cut outcomes in every replay of the seed.
	if index == 0 {
		return referenceExpr{op: "eq", args: []referenceExpr{{op: "var", name: names[0]}, {op: "var", name: names[0]}}}
	}
	if index == 2 {
		return referenceExpr{op: "lt", args: []referenceExpr{{op: "var", name: names[0]}, {op: "var", name: names[0]}}}
	}

	switch operator {
	case "and", "or":
		return referenceExpr{op: operator, args: []referenceExpr{
			generateReferenceComparison(rng, names),
			generateReferenceComparison(rng, names),
			generateReferenceComparison(rng, names),
		}}
	case "not":
		return referenceExpr{op: "not", args: []referenceExpr{generateReferenceComparison(rng, names)}}
	case "implies":
		return referenceExpr{op: "implies", args: []referenceExpr{
			generateReferenceComparison(rng, names),
			generateReferenceComparison(rng, names),
		}}
	default:
		return referenceExpr{op: operator, args: []referenceExpr{
			generateReferenceNumber(rng, names, 2),
			generateReferenceNumber(rng, names, 2),
		}}
	}
}

func generateReferenceComparison(rng *rand.Rand, names []string) referenceExpr {
	operators := []string{"eq", "ne", "lt", "lte", "gt", "gte"}
	return referenceExpr{op: operators[rng.Intn(len(operators))], args: []referenceExpr{
		generateReferenceNumber(rng, names, 2),
		generateReferenceNumber(rng, names, 2),
	}}
}

func generateReferenceNumber(rng *rand.Rand, names []string, depth int) referenceExpr {
	if depth == 0 || rng.Intn(4) == 0 {
		if rng.Intn(2) == 0 {
			return referenceExpr{op: "var", name: names[rng.Intn(len(names))]}
		}
		value := int64(rng.Intn(13) - 6)
		if rng.Intn(40) == 0 {
			if rng.Intn(2) == 0 {
				value = -1 << 63
			} else {
				value = 1<<63 - 1
			}
		}
		return referenceExpr{op: "const", value: value}
	}

	operators := []string{"add", "mul", "sub", "min", "max"}
	operator := operators[rng.Intn(len(operators))]
	arity := 2
	if operator != "sub" && rng.Intn(2) == 0 {
		arity = 3
	}
	args := make([]referenceExpr, arity)
	for index := range args {
		args[index] = generateReferenceNumber(rng, names, depth-1)
	}
	return referenceExpr{op: operator, args: args}
}

func runReferenceSearch(manifest referenceManifest) referenceResult {
	variables := make([]referenceVariable, len(manifest.variables))
	for index, variable := range manifest.variables {
		variables[index] = referenceVariable{name: variable.name, values: append([]int64(nil), variable.values...)}
		sort.Slice(variables[index].values, func(left, right int) bool {
			return variables[index].values[left] < variables[index].values[right]
		})
	}
	sort.Slice(variables, func(left, right int) bool {
		return variables[left].name < variables[right].name
	})
	names := make([]string, len(variables))
	for index, variable := range variables {
		names[index] = variable.name
	}

	result := referenceResult{space: referenceSpaceSize(variables)}
	assignment := make(map[string]int64, len(variables))
	var bestNorm *big.Int
	var visit func(int) bool
	visit = func(variableIndex int) bool {
		if variableIndex == len(variables) {
			if result.evaluated >= manifest.budget {
				return false
			}
			result.evaluated++
			if !referenceBoolean(manifest.assertion, assignment) {
				candidateNorm := referenceAbsoluteSum(assignment, names)
				if result.witness == nil || candidateNorm.Cmp(bestNorm) < 0 ||
					(candidateNorm.Cmp(bestNorm) == 0 && referenceLexLess(assignment, result.witness, names)) {
					result.witness = cloneReferenceAssignment(assignment)
					bestNorm = candidateNorm
				}
			}
			return true
		}

		variable := variables[variableIndex]
		for _, value := range variable.values {
			assignment[variable.name] = value
			if !visit(variableIndex + 1) {
				return false
			}
		}
		delete(assignment, variable.name)
		return true
	}
	visit(0)

	if result.evaluated == result.space {
		if result.witness == nil {
			result.status = string(origen.NoCounterexample)
		} else {
			result.status = string(origen.CounterexampleFound)
		}
	} else {
		result.status = string(origen.SearchIncomplete)
	}
	return result
}

func referenceNumber(expression referenceExpr, assignment map[string]int64) *big.Int {
	switch expression.op {
	case "var":
		return big.NewInt(assignment[expression.name])
	case "const":
		return big.NewInt(expression.value)
	}

	values := make([]*big.Int, len(expression.args))
	for index, argument := range expression.args {
		values[index] = referenceNumber(argument, assignment)
	}
	switch expression.op {
	case "add":
		result := new(big.Int)
		for _, value := range values {
			result.Add(result, value)
		}
		return result
	case "mul":
		result := big.NewInt(1)
		for _, value := range values {
			result.Mul(result, value)
		}
		return result
	case "sub":
		return new(big.Int).Sub(values[0], values[1])
	case "min", "max":
		result := new(big.Int).Set(values[0])
		for _, value := range values[1:] {
			comparison := value.Cmp(result)
			if (expression.op == "min" && comparison < 0) || (expression.op == "max" && comparison > 0) {
				result.Set(value)
			}
		}
		return result
	default:
		panic("reference generator created an unknown numeric operator: " + expression.op)
	}
}

func referenceBoolean(expression referenceExpr, assignment map[string]int64) bool {
	switch expression.op {
	case "eq", "ne", "lt", "lte", "gt", "gte":
		comparison := referenceNumber(expression.args[0], assignment).Cmp(referenceNumber(expression.args[1], assignment))
		switch expression.op {
		case "eq":
			return comparison == 0
		case "ne":
			return comparison != 0
		case "lt":
			return comparison < 0
		case "lte":
			return comparison <= 0
		case "gt":
			return comparison > 0
		default:
			return comparison >= 0
		}
	case "and":
		for _, argument := range expression.args {
			if !referenceBoolean(argument, assignment) {
				return false
			}
		}
		return true
	case "or":
		for _, argument := range expression.args {
			if referenceBoolean(argument, assignment) {
				return true
			}
		}
		return false
	case "not":
		return !referenceBoolean(expression.args[0], assignment)
	case "implies":
		return !referenceBoolean(expression.args[0], assignment) || referenceBoolean(expression.args[1], assignment)
	default:
		panic("reference generator created an unknown boolean operator: " + expression.op)
	}
}

func referenceAbsoluteSum(assignment map[string]int64, names []string) *big.Int {
	sum := new(big.Int)
	for _, name := range names {
		absolute := new(big.Int).SetInt64(assignment[name])
		absolute.Abs(absolute)
		sum.Add(sum, absolute)
	}
	return sum
}

func referenceLexLess(left, right map[string]int64, names []string) bool {
	for _, name := range names {
		if left[name] != right[name] {
			return left[name] < right[name]
		}
	}
	return false
}

func referenceSpaceSize(variables []referenceVariable) uint64 {
	size := uint64(1)
	for _, variable := range variables {
		size *= uint64(len(variable.values))
	}
	return size
}

func cloneReferenceAssignment(assignment map[string]int64) map[string]int64 {
	copy := make(map[string]int64, len(assignment))
	for name, value := range assignment {
		copy[name] = value
	}
	return copy
}

func sameAssignment(left, right map[string]int64) bool {
	if len(left) != len(right) {
		return false
	}
	for name, value := range left {
		other, exists := right[name]
		if !exists || other != value {
			return false
		}
	}
	return true
}

func toProductionManifest(manifest referenceManifest) origen.Manifest {
	variables := make([]origen.Variable, len(manifest.variables))
	for index, variable := range manifest.variables {
		variables[index] = origen.Variable{Name: variable.name, Values: append([]int64(nil), variable.values...)}
	}
	return origen.Manifest{
		Version:   1,
		Claim:     manifest.claim,
		Variables: variables,
		Assertion: toProductionExpr(manifest.assertion),
		Budget:    manifest.budget,
	}
}

func toProductionExpr(expression referenceExpr) origen.Expr {
	converted := origen.Expr{Op: expression.op, Name: expression.name}
	if expression.op == "const" {
		value := expression.value
		converted.Value = &value
	}
	if expression.args != nil {
		converted.Args = make([]origen.Expr, len(expression.args))
		for index, argument := range expression.args {
			converted.Args[index] = toProductionExpr(argument)
		}
	}
	return converted
}

func collectReferenceOperators(expression referenceExpr, operators map[string]bool) {
	operators[expression.op] = true
	for _, argument := range expression.args {
		collectReferenceOperators(argument, operators)
	}
}

func reproduceManifest(t *testing.T, manifest origen.Manifest) string {
	t.Helper()
	encoded, err := json.MarshalIndent(manifest, "", "  ")
	if err != nil {
		return fmt.Sprintf("<cannot encode manifest: %v>", err)
	}
	return string(encoded)
}
