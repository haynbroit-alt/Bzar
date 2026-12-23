package origen

import (
	"fmt"
	"math/big"
)

type Expr struct {
	Op       string `json:"op"`
	Name     string `json:"name,omitempty"`
	Value    *int64 `json:"value,omitempty"`
	Args     []Expr `json:"args,omitempty"`
	decoded  bool
	hasName  bool
	hasValue bool
	hasArgs  bool
}

type expressionKind uint8

const (
	numberKind expressionKind = iota + 1
	booleanKind
)

func inferExprType(expression Expr, variables map[string]struct{}, depth int, visited *int) (expressionKind, error) {
	*visited++
	if *visited > MaxExpressionNodes {
		return 0, fmt.Errorf("expression exceeds %d nodes", MaxExpressionNodes)
	}
	if depth > MaxExpressionDepth {
		return 0, fmt.Errorf("expression exceeds depth %d", MaxExpressionDepth)
	}
	if err := expression.validateJSONShape(); err != nil {
		return 0, err
	}

	switch expression.Op {
	case "var":
		if expression.Name == "" || expression.Value != nil || len(expression.Args) != 0 {
			return 0, fmt.Errorf("var requires only a name")
		}
		if !identifierPattern.MatchString(expression.Name) {
			return 0, fmt.Errorf("invalid variable reference %q", expression.Name)
		}
		if _, exists := variables[expression.Name]; !exists {
			return 0, fmt.Errorf("unknown variable %q", expression.Name)
		}
		return numberKind, nil
	case "const":
		if expression.Name != "" || expression.Value == nil || len(expression.Args) != 0 {
			return 0, fmt.Errorf("const requires only an integer value")
		}
		return numberKind, nil
	}

	if expression.Name != "" || expression.Value != nil {
		return 0, fmt.Errorf("operator %q does not accept name or value fields", expression.Op)
	}
	childKinds := make([]expressionKind, len(expression.Args))
	for index, argument := range expression.Args {
		kind, err := inferExprType(argument, variables, depth+1, visited)
		if err != nil {
			return 0, err
		}
		childKinds[index] = kind
	}

	switch expression.Op {
	case "add", "mul", "min", "max":
		if len(childKinds) < 2 {
			return 0, fmt.Errorf("%s requires at least two arguments", expression.Op)
		}
		if err := requireKinds(expression.Op, childKinds, numberKind); err != nil {
			return 0, err
		}
		return numberKind, nil
	case "sub":
		if err := requireArity(expression.Op, childKinds, 2); err != nil {
			return 0, err
		}
		if err := requireKinds(expression.Op, childKinds, numberKind); err != nil {
			return 0, err
		}
		return numberKind, nil
	case "eq", "ne", "lt", "lte", "gt", "gte":
		if err := requireArity(expression.Op, childKinds, 2); err != nil {
			return 0, err
		}
		if err := requireKinds(expression.Op, childKinds, numberKind); err != nil {
			return 0, err
		}
		return booleanKind, nil
	case "and", "or":
		if len(childKinds) < 2 {
			return 0, fmt.Errorf("%s requires at least two arguments", expression.Op)
		}
		if err := requireKinds(expression.Op, childKinds, booleanKind); err != nil {
			return 0, err
		}
		return booleanKind, nil
	case "not":
		if err := requireArity(expression.Op, childKinds, 1); err != nil {
			return 0, err
		}
		if err := requireKinds(expression.Op, childKinds, booleanKind); err != nil {
			return 0, err
		}
		return booleanKind, nil
	case "implies":
		if err := requireArity(expression.Op, childKinds, 2); err != nil {
			return 0, err
		}
		if err := requireKinds(expression.Op, childKinds, booleanKind); err != nil {
			return 0, err
		}
		return booleanKind, nil
	default:
		return 0, fmt.Errorf("unknown operator %q", expression.Op)
	}
}

func requireArity(operator string, kinds []expressionKind, want int) error {
	if len(kinds) != want {
		return fmt.Errorf("%s requires exactly %d arguments", operator, want)
	}
	return nil
}

func requireKinds(operator string, kinds []expressionKind, want expressionKind) error {
	for _, kind := range kinds {
		if kind != want {
			return fmt.Errorf("%s received an argument of the wrong type", operator)
		}
	}
	return nil
}

type runtimeValue struct {
	kind    expressionKind
	number  *big.Int
	boolean bool
}

func evaluate(expression Expr, environment map[string]int64) (runtimeValue, error) {
	switch expression.Op {
	case "var":
		value, exists := environment[expression.Name]
		if !exists {
			return runtimeValue{}, fmt.Errorf("missing value for variable %q", expression.Name)
		}
		return runtimeValue{kind: numberKind, number: big.NewInt(value)}, nil
	case "const":
		return runtimeValue{kind: numberKind, number: big.NewInt(*expression.Value)}, nil
	}

	values := make([]runtimeValue, len(expression.Args))
	for index, argument := range expression.Args {
		value, err := evaluate(argument, environment)
		if err != nil {
			return runtimeValue{}, err
		}
		values[index] = value
	}

	newNumber := func(value *big.Int) runtimeValue {
		return runtimeValue{kind: numberKind, number: value}
	}
	newBoolean := func(value bool) runtimeValue {
		return runtimeValue{kind: booleanKind, boolean: value}
	}

	switch expression.Op {
	case "add":
		result := new(big.Int)
		for _, value := range values {
			result.Add(result, value.number)
		}
		return newNumber(result), nil
	case "mul":
		result := big.NewInt(1)
		for _, value := range values {
			result.Mul(result, value.number)
		}
		return newNumber(result), nil
	case "sub":
		return newNumber(new(big.Int).Sub(values[0].number, values[1].number)), nil
	case "min", "max":
		result := new(big.Int).Set(values[0].number)
		for _, value := range values[1:] {
			comparison := value.number.Cmp(result)
			if (expression.Op == "min" && comparison < 0) || (expression.Op == "max" && comparison > 0) {
				result.Set(value.number)
			}
		}
		return newNumber(result), nil
	case "eq":
		return newBoolean(values[0].number.Cmp(values[1].number) == 0), nil
	case "ne":
		return newBoolean(values[0].number.Cmp(values[1].number) != 0), nil
	case "lt":
		return newBoolean(values[0].number.Cmp(values[1].number) < 0), nil
	case "lte":
		return newBoolean(values[0].number.Cmp(values[1].number) <= 0), nil
	case "gt":
		return newBoolean(values[0].number.Cmp(values[1].number) > 0), nil
	case "gte":
		return newBoolean(values[0].number.Cmp(values[1].number) >= 0), nil
	case "and":
		result := true
		for _, value := range values {
			result = result && value.boolean
		}
		return newBoolean(result), nil
	case "or":
		result := false
		for _, value := range values {
			result = result || value.boolean
		}
		return newBoolean(result), nil
	case "not":
		return newBoolean(!values[0].boolean), nil
	case "implies":
		return newBoolean(!values[0].boolean || values[1].boolean), nil
	default:
		return runtimeValue{}, fmt.Errorf("unknown operator %q", expression.Op)
	}
}
