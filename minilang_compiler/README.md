# MiniLang Compiler

A full-featured compiler for **MiniLang** written in Python targeting **LLVM IR** using `llvmlite`.

## Language Features
- Variables (`let`)
- Integers and floats
- Arithmetic (`+`, `-`, `*`, `/`)
- Comparisons (`==`, `!=`, `<`, `>`, `<=`, `>=`)
- If / else statements
- While loops
- Functions (with parameters and return)
- Print statement
- Block scoping

## How to use

```bash
python minilang.py program.mlang
```

It will:
1. Parse the source
2. Generate LLVM IR
3. JIT compile and run it

## Example program

```minilang
func main() {
    let x: int = 42;
    let y: int = 8;
    if (x > y) {
        print(x);
    } else {
        print(y);
    }
}
```

## Requirements

```bash
pip install llvmlite lark-parser
```