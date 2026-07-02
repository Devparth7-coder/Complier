#!/usr/bin/env python3
"""
MiniLang Compiler
A full-featured compiler for MiniLang targeting LLVM IR using llvmlite.
"""

import sys
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Union
from enum import Enum, auto

from lark import Lark, Transformer, Token, Tree, v_args
import llvmlite.ir as ir
import llvmlite.binding as llvm

# ====================== GRAMMAR ======================

GRAMMAR = r"""
start: program

program: (func_def | statement)*

statement: let_stmt
         | if_stmt
         | while_stmt
         | return_stmt
         | print_stmt
         | expr_stmt
         | block_stmt

let_stmt: "let" NAME ":" type_ "=" expr ";"
if_stmt: "if" "(" expr ")" block [ "else" block ]
while_stmt: "while" "(" expr ")" block
return_stmt: "return" expr? ";"
print_stmt: "print" "(" expr ")" ";"
expr_stmt: expr ";"
block_stmt: "{" statement* "}"

func_def: "func" NAME "(" params? ")" [ ":" type_ ] block

params: param ("," param)*
param: NAME ":" type_

type_: "int" | "float" | "bool" | "void"

expr: logical_or

logical_or: logical_and ( "||" logical_and )*
logical_and: equality ( "&&" equality )*
equality: comparison ( ( "==" | "!=" ) comparison )*
comparison: term ( ( "<" | ">" | "<=" | ">=" ) term )*
term: factor ( ( "+" | "-" ) factor )*
factor: unary ( ( "*" | "/" | "%" ) unary )*
unary: ( "!" | "-" ) unary | primary

primary: NUMBER
       | NAME
       | "true"
       | "false"
       | "(" expr ")"
       | call_expr

call_expr: NAME "(" args? ")"

args: expr ("," expr)*

block: "{" statement* "}"

%import common.NUMBER
%import common.CNAME -> NAME
%import common.WS
%ignore WS
COMMENT: /\/\/.*/
%ignore COMMENT
"""

# ====================== AST NODES ======================

class TypeKind(Enum):
    INT = auto()
    FLOAT = auto()
    BOOL = auto()
    VOID = auto()

@dataclass
class Type:
    kind: TypeKind

    def __str__(self):
        return self.kind.name.lower()

INT_TYPE = Type(TypeKind.INT)
FLOAT_TYPE = Type(TypeKind.FLOAT)
BOOL_TYPE = Type(TypeKind.BOOL)
VOID_TYPE = Type(TypeKind.VOID)

@dataclass
class ASTNode:
    pass

@dataclass
class Program(ASTNode):
    items: List[ASTNode]

@dataclass
class FuncDef(ASTNode):
    name: str
    params: List[tuple]  # [(name, Type), ...]
    return_type: Type
    body: List[ASTNode]

@dataclass
class LetStmt(ASTNode):
    name: str
    type: Type
    value: ASTNode

@dataclass
class IfStmt(ASTNode):
    condition: ASTNode
    then_body: List[ASTNode]
    else_body: Optional[List[ASTNode]] = None

@dataclass
class WhileStmt(ASTNode):
    condition: ASTNode
    body: List[ASTNode]

@dataclass
class ReturnStmt(ASTNode):
    value: Optional[ASTNode] = None

@dataclass
class PrintStmt(ASTNode):
    value: ASTNode

@dataclass
class ExprStmt(ASTNode):
    expr: ASTNode

@dataclass
class BlockStmt(ASTNode):
    statements: List[ASTNode]

@dataclass
class BinaryOp(ASTNode):
    left: ASTNode
    op: str
    right: ASTNode

@dataclass
class UnaryOp(ASTNode):
    op: str
    operand: ASTNode

@dataclass
class CallExpr(ASTNode):
    name: str
    args: List[ASTNode]

@dataclass
class VarRef(ASTNode):
    name: str

@dataclass
class Number(ASTNode):
    value: Union[int, float]
    type: Type

@dataclass
class BoolLit(ASTNode):
    value: bool

# ====================== PARSER ======================

class MiniLangTransformer(Transformer):
    def __init__(self):
        super().__init__()

    def start(self, items):
        return Program(items)

    def program(self, items):
        return items

    def statement(self, items):
        return items[0]

    def let_stmt(self, items):
        name = items[0].value
        typ = items[1]
        value = items[2]
        return LetStmt(name, typ, value)

    def if_stmt(self, items):
        cond = items[0]
        then_body = items[1]
        else_body = items[2] if len(items) > 2 else None
        return IfStmt(cond, then_body, else_body)

    def while_stmt(self, items):
        return WhileStmt(items[0], items[1])

    def return_stmt(self, items):
        return ReturnStmt(items[0] if items else None)

    def print_stmt(self, items):
        return PrintStmt(items[0])

    def expr_stmt(self, items):
        return ExprStmt(items[0])

    def block_stmt(self, items):
        return BlockStmt(items)

    def func_def(self, items):
        name = items[0].value
        params = []
        return_type = VOID_TYPE
        body = []
        
        idx = 1
        if isinstance(items[idx], list):  # params
            params = items[idx]
            idx += 1
        
        if isinstance(items[idx], Type):
            return_type = items[idx]
            idx += 1
        
        body = items[idx]
        return FuncDef(name, params, return_type, body)

    def params(self, items):
        return items

    def param(self, items):
        name = items[0].value
        typ = items[1]
        return (name, typ)

    def type_(self, items):
        t = items[0].value
        if t == "int":
            return INT_TYPE
        elif t == "float":
            return FLOAT_TYPE
        elif t == "bool":
            return BOOL_TYPE
        else:
            return VOID_TYPE

    def block(self, items):
        return items

    # Expressions
    def expr(self, items):
        return items[0]

    def logical_or(self, items):
        return self._binop(items, "||")

    def logical_and(self, items):
        return self._binop(items, "&&")

    def equality(self, items):
        return self._binop(items, ["==", "!="])

    def comparison(self, items):
        return self._binop(items, ["<", ">", "<=", ">="])

    def term(self, items):
        return self._binop(items, ["+", "-"])

    def factor(self, items):
        return self._binop(items, ["*", "/", "%"])

    def _binop(self, items, ops):
        if len(items) == 1:
            return items[0]
        left = items[0]
        for i in range(1, len(items), 2):
            op = items[i].value if isinstance(items[i], Token) else items[i]
            right = items[i + 1]
            left = BinaryOp(left, op, right)
        return left

    def unary(self, items):
        if len(items) == 1:
            return items[0]
        op = items[0].value
        operand = items[1]
        return UnaryOp(op, operand)

    def primary(self, items):
        return items[0]

    def call_expr(self, items):
        name = items[0].value
        args = items[1] if len(items) > 1 else []
        return CallExpr(name, args)

    def args(self, items):
        return items

    def NUMBER(self, token):
        val = token.value
        if "." in val:
            return Number(float(val), FLOAT_TYPE)
        return Number(int(val), INT_TYPE)

    def NAME(self, token):
        return VarRef(token.value)

    def true(self, _):
        return BoolLit(True)

    def false(self, _):
        return BoolLit(False)

    def block_stmt(self, items):
        return BlockStmt(items)

# ====================== CODE GENERATOR ======================

class CodeGenerator:
    def __init__(self):
        self.module = ir.Module(name="minilang_module")
        self.builder = None
        self.func = None
        
        # Symbol tables
        self.variables: Dict[str, ir.Value] = {}  # name -> alloca
        self.functions: Dict[str, ir.Function] = {}
        self.function_types: Dict[str, Type] = {}
        
        # Type mappings
        self.llvm_int = ir.IntType(32)
        self.llvm_float = ir.FloatType()
        self.llvm_bool = ir.IntType(1)
        self.llvm_void = ir.VoidType()
        
        # For printf
        self.printf = None
        
        # Current function return type
        self.current_return_type: Optional[Type] = None
        
        # Loop blocks for break/continue (not implemented yet but ready)
        self.loop_stack = []

    def _get_llvm_type(self, t: Type) -> ir.Type:
        if t.kind == TypeKind.INT:
            return self.llvm_int
        elif t.kind == TypeKind.FLOAT:
            return self.llvm_float
        elif t.kind == TypeKind.BOOL:
            return self.llvm_bool
        else:
            return self.llvm_void

    def _declare_printf(self):
        if self.printf is not None:
            return self.printf
            
        printf_ty = ir.FunctionType(
            self.llvm_int, 
            [ir.PointerType(ir.IntType(8))], 
            var_arg=True
        )
        self.printf = ir.Function(self.module, printf_ty, name="printf")
        return self.printf

    def generate(self, program: Program) -> ir.Module:
        # First pass: declare all functions
        for item in program.items:
            if isinstance(item, FuncDef):
                self._declare_function(item)
        
        # Second pass: generate code
        for item in program.items:
            if isinstance(item, FuncDef):
                self._generate_function(item)
            else:
                # Top level statements -> put in main if no main exists
                pass
        
        # Create main wrapper if needed
        if "main" not in self.functions:
            self._create_default_main(program)
        
        return self.module

    def _declare_function(self, func_def: FuncDef):
        param_types = [self._get_llvm_type(p[1]) for p in func_def.params]
        return_type = self._get_llvm_type(func_def.return_type)
        
        func_type = ir.FunctionType(return_type, param_types)
        func = ir.Function(self.module, func_type, name=func_def.name)
        
        self.functions[func_def.name] = func
        self.function_types[func_def.name] = func_def.return_type
        
        # Set argument names
        for i, (arg_name, _) in enumerate(func_def.params):
            func.args[i].name = arg_name

    def _generate_function(self, func_def: FuncDef):
        func = self.functions[func_def.name]
        self.func = func
        self.current_return_type = func_def.return_type
        
        # Create entry block
        entry_block = func.append_basic_block(name="entry")
        self.builder = ir.IRBuilder(entry_block)
        
        # Reset local variables
        self.variables = {}
        
        # Allocate parameters
        for i, (arg_name, arg_type) in enumerate(func_def.params):
            llvm_type = self._get_llvm_type(arg_type)
            alloca = self.builder.alloca(llvm_type, name=arg_name)
            self.builder.store(func.args[i], alloca)
            self.variables[arg_name] = alloca
        
        # Generate body
        for stmt in func_def.body:
            self._generate_statement(stmt)
        
        # Add implicit return if void
        if func_def.return_type.kind == TypeKind.VOID:
            if not self.builder.block.is_terminated:
                self.builder.ret_void()
        
        self.builder = None
        self.func = None
        self.current_return_type = None

    def _create_default_main(self, program: Program):
        """Create a main function that runs top-level statements"""
        main_type = ir.FunctionType(self.llvm_int, [])
        main_func = ir.Function(self.module, main_type, name="main")
        
        entry = main_func.append_basic_block("entry")
        self.builder = ir.IRBuilder(entry)
        self.func = main_func
        self.variables = {}
        self.current_return_type = INT_TYPE
        
        for item in program.items:
            if not isinstance(item, FuncDef):
                self._generate_statement(item)
        
        self.builder.ret(ir.Constant(self.llvm_int, 0))
        
        self.builder = None
        self.func = None

    def _generate_statement(self, stmt: ASTNode):
        if isinstance(stmt, LetStmt):
            self._generate_let(stmt)
        elif isinstance(stmt, IfStmt):
            self._generate_if(stmt)
        elif isinstance(stmt, WhileStmt):
            self._generate_while(stmt)
        elif isinstance(stmt, ReturnStmt):
            self._generate_return(stmt)
        elif isinstance(stmt, PrintStmt):
            self._generate_print(stmt)
        elif isinstance(stmt, ExprStmt):
            self._generate_expr(stmt.expr)
        elif isinstance(stmt, BlockStmt):
            for s in stmt.statements:
                self._generate_statement(s)
        else:
            raise Exception(f"Unknown statement type: {type(stmt)}")

    def _generate_let(self, stmt: LetStmt):
        llvm_type = self._get_llvm_type(stmt.type)
        alloca = self.builder.alloca(llvm_type, name=stmt.name)
        
        value = self._generate_expr(stmt.value)
        
        # Type cast if needed
        value = self._cast_if_needed(value, stmt.type)
        
        self.builder.store(value, alloca)
        self.variables[stmt.name] = alloca

    def _cast_if_needed(self, value: ir.Value, target_type: Type) -> ir.Value:
        val_type = value.type
        
        if target_type.kind == TypeKind.INT and isinstance(val_type, ir.FloatType):
            return self.builder.fptosi(value, self.llvm_int)
        elif target_type.kind == TypeKind.FLOAT and isinstance(val_type, ir.IntType):
            return self.builder.sitofp(value, self.llvm_float)
        elif target_type.kind == TypeKind.BOOL:
            if isinstance(val_type, ir.IntType) and val_type.width > 1:
                return self.builder.icmp_unsigned("!=", value, ir.Constant(val_type, 0))
        return value

    def _generate_if(self, stmt: IfStmt):
        cond = self._generate_expr(stmt.condition)
        cond = self._to_bool(cond)
        
        then_block = self.func.append_basic_block("then")
        else_block = self.func.append_basic_block("else") if stmt.else_body else None
        merge_block = self.func.append_basic_block("ifcont")
        
        if stmt.else_body:
            self.builder.cbranch(cond, then_block, else_block)
        else:
            self.builder.cbranch(cond, then_block, merge_block)
        
        # Then
        self.builder.position_at_end(then_block)
        for s in stmt.then_body:
            self._generate_statement(s)
        if not self.builder.block.is_terminated:
            self.builder.branch(merge_block)
        
        # Else
        if stmt.else_body:
            self.builder.position_at_end(else_block)
            for s in stmt.else_body:
                self._generate_statement(s)
            if not self.builder.block.is_terminated:
                self.builder.branch(merge_block)
        
        self.builder.position_at_end(merge_block)

    def _generate_while(self, stmt: WhileStmt):
        cond_block = self.func.append_basic_block("while_cond")
        body_block = self.func.append_basic_block("while_body")
        end_block = self.func.append_basic_block("while_end")
        
        self.builder.branch(cond_block)
        
        # Condition
        self.builder.position_at_end(cond_block)
        cond = self._generate_expr(stmt.condition)
        cond = self._to_bool(cond)
        self.builder.cbranch(cond, body_block, end_block)
        
        # Body
        self.builder.position_at_end(body_block)
        self.loop_stack.append((cond_block, end_block))
        for s in stmt.body:
            self._generate_statement(s)
        self.loop_stack.pop()
        
        if not self.builder.block.is_terminated:
            self.builder.branch(cond_block)
        
        self.builder.position_at_end(end_block)

    def _generate_return(self, stmt: ReturnStmt):
        if stmt.value is None:
            self.builder.ret_void()
        else:
            value = self._generate_expr(stmt.value)
            target_type = self.current_return_type
            
            if target_type.kind == TypeKind.VOID:
                self.builder.ret_void()
            else:
                value = self._cast_if_needed(value, target_type)
                self.builder.ret(value)

    def _generate_print(self, stmt: PrintStmt):
        value = self._generate_expr(stmt.value)
        printf = self._declare_printf()
        
        if isinstance(value.type, ir.IntType):
            fmt = ir.Constant(ir.ArrayType(ir.IntType(8), 4), bytearray(b"%d\n\0"))
            fmt_ptr = self.builder.bitcast(
                self.builder.alloca(fmt.type, name="fmt_int"),
                ir.PointerType(ir.IntType(8))
            )
            self.builder.store(fmt, fmt_ptr)
            self.builder.call(printf, [fmt_ptr, value])
        elif isinstance(value.type, ir.FloatType):
            fmt = ir.Constant(ir.ArrayType(ir.IntType(8), 4), bytearray(b"%f\n\0"))
            fmt_ptr = self.builder.bitcast(
                self.builder.alloca(fmt.type, name="fmt_float"),
                ir.PointerType(ir.IntType(8))
            )
            self.builder.store(fmt, fmt_ptr)
            self.builder.call(printf, [fmt_ptr, value])
        elif isinstance(value.type, ir.IntType) and value.type.width == 1:
            # bool
            fmt = ir.Constant(ir.ArrayType(ir.IntType(8), 4), bytearray(b"%d\n\0"))
            fmt_ptr = self.builder.bitcast(
                self.builder.alloca(fmt.type, name="fmt_bool"),
                ir.PointerType(ir.IntType(8))
            )
            self.builder.store(fmt, fmt_ptr)
            self.builder.call(printf, [fmt_ptr, self.builder.zext(value, self.llvm_int)])

    def _generate_expr(self, expr: ASTNode) -> ir.Value:
        if isinstance(expr, Number):
            if expr.type.kind == TypeKind.INT:
                return ir.Constant(self.llvm_int, expr.value)
            else:
                return ir.Constant(self.llvm_float, expr.value)
        elif isinstance(expr, BoolLit):
            return ir.Constant(self.llvm_bool, 1 if expr.value else 0)
        elif isinstance(expr, VarRef):
            if expr.name not in self.variables:
                raise Exception(f"Undefined variable: {expr.name}")
            alloca = self.variables[expr.name]
            return self.builder.load(alloca, name=expr.name)
        elif isinstance(expr, BinaryOp):
            return self._generate_binary(expr)
        elif isinstance(expr, UnaryOp):
            return self._generate_unary(expr)
        elif isinstance(expr, CallExpr):
            return self._generate_call(expr)
        else:
            raise Exception(f"Unknown expression: {type(expr)}")

    def _generate_binary(self, expr: BinaryOp) -> ir.Value:
        left = self._generate_expr(expr.left)
        right = self._generate_expr(expr.right)
        
        # Promote int to float if needed
        if isinstance(left.type, ir.IntType) and isinstance(right.type, ir.FloatType):
            left = self.builder.sitofp(left, self.llvm_float)
        elif isinstance(left.type, ir.FloatType) and isinstance(right.type, ir.IntType):
            right = self.builder.sitofp(right, self.llvm_float)
        
        is_float = isinstance(left.type, ir.FloatType)
        
        op = expr.op
        
        if op == "+":
            if is_float:
                return self.builder.fadd(left, right)
            else:
                return self.builder.add(left, right)
        elif op == "-":
            if is_float:
                return self.builder.fsub(left, right)
            else:
                return self.builder.sub(left, right)
        elif op == "*":
            if is_float:
                return self.builder.fmul(left, right)
            else:
                return self.builder.mul(left, right)
        elif op == "/":
            if is_float:
                return self.builder.fdiv(left, right)
            else:
                return self.builder.sdiv(left, right)
        elif op == "%":
            if is_float:
                return self.builder.frem(left, right)
            else:
                return self.builder.srem(left, right)
        
        # Comparisons
        elif op in ["==", "!=", "<", ">", "<=", ">="]:
            if is_float:
                if op == "==":
                    return self.builder.fcmp_ordered("==", left, right)
                elif op == "!=":
                    return self.builder.fcmp_ordered("!=", left, right)
                elif op == "<":
                    return self.builder.fcmp_ordered("<", left, right)
                elif op == ">":
                    return self.builder.fcmp_ordered(">", left, right)
                elif op == "<=":
                    return self.builder.fcmp_ordered("<=", left, right)
                elif op == ">=":
                    return self.builder.fcmp_ordered(">=", left, right)
            else:
                # integer comparison
                if op == "==":
                    return self.builder.icmp_signed("==", left, right)
                elif op == "!=":
                    return self.builder.icmp_signed("!=", left, right)
                elif op == "<":
                    return self.builder.icmp_signed("<", left, right)
                elif op == ">":
                    return self.builder.icmp_signed(">", left, right)
                elif op == "<=":
                    return self.builder.icmp_signed("<=", left, right)
                elif op == ">=":
                    return self.builder.icmp_signed(">=", left, right)
        
        elif op == "&&" or op == "||":
            # Logical ops - convert to bool first
            left = self._to_bool(left)
            right = self._to_bool(right)
            if op == "&&":
                return self.builder.and_(left, right)
            else:
                return self.builder.or_(left, right)
        
        raise Exception(f"Unsupported binary operator: {op}")

    def _generate_unary(self, expr: UnaryOp) -> ir.Value:
        operand = self._generate_expr(expr.operand)
        
        if expr.op == "-":
            if isinstance(operand.type, ir.FloatType):
                return self.builder.fsub(ir.Constant(self.llvm_float, 0.0), operand)
            else:
                return self.builder.sub(ir.Constant(self.llvm_int, 0), operand)
        elif expr.op == "!":
            operand = self._to_bool(operand)
            return self.builder.not_(operand)
        
        return operand

    def _generate_call(self, expr: CallExpr) -> ir.Value:
        if expr.name not in self.functions:
            raise Exception(f"Undefined function: {expr.name}")
        
        func = self.functions[expr.name]
        args = [self._generate_expr(arg) for arg in expr.args]
        
        # Cast arguments if needed
        casted_args = []
        for i, arg_val in enumerate(args):
            expected_type = func.args[i].type if i < len(func.args) else None
            if expected_type and arg_val.type != expected_type:
                if isinstance(expected_type, ir.IntType) and isinstance(arg_val.type, ir.FloatType):
                    casted_args.append(self.builder.fptosi(arg_val, expected_type))
                elif isinstance(expected_type, ir.FloatType) and isinstance(arg_val.type, ir.IntType):
                    casted_args.append(self.builder.sitofp(arg_val, expected_type))
                else:
                    casted_args.append(arg_val)
            else:
                casted_args.append(arg_val)
        
        return self.builder.call(func, casted_args)

    def _to_bool(self, value: ir.Value) -> ir.Value:
        if isinstance(value.type, ir.IntType) and value.type.width == 1:
            return value
        if isinstance(value.type, ir.IntType):
            return self.builder.icmp_signed("!=", value, ir.Constant(value.type, 0))
        if isinstance(value.type, ir.FloatType):
            zero = ir.Constant(self.llvm_float, 0.0)
            return self.builder.fcmp_ordered("!=", value, zero)
        return value

# ====================== COMPILER DRIVER ======================

def compile_and_run(source_code: str, output_ir: bool = False):
    # Parse
    parser = Lark(GRAMMAR, parser="lalr", transformer=MiniLangTransformer())
    try:
        ast = parser.parse(source_code)
    except Exception as e:
        print(f"Parse error: {e}")
        return None
    
    # Generate LLVM
    codegen = CodeGenerator()
    try:
        module = codegen.generate(ast)
    except Exception as e:
        print(f"Codegen error: {e}")
        import traceback
        traceback.print_exc()
        return None
    
    if output_ir:
        print(module)
        return module
    
    # Initialize LLVM
    llvm.initialize()
    llvm.initialize_native_target()
    llvm.initialize_native_asmprinter()
    
    # Create execution engine
    target = llvm.Target.from_default_triple()
    target_machine = target.create_target_machine()
    
    # Compile
    llvm_module = llvm.parse_assembly(str(module))
    llvm_module.verify()
    
    engine = llvm.create_mcjit_compiler(llvm_module, target_machine)
    
    # Find main
    main_func_ptr = engine.get_function_address("main")
    
    if main_func_ptr == 0:
        print("Error: No main function found")
        return None
    
    # Run
    from ctypes import CFUNCTYPE
    cfunc = CFUNCTYPE(ctypes.c_int)(main_func_ptr)
    result = cfunc()
    
    print(f"\nProgram exited with code: {result}")
    return result

# ====================== MAIN ======================

if __name__ == "__main__":
    import ctypes
    
    if len(sys.argv) < 2:
        print("Usage: python minilang.py <file.mlang> [--ir]")
        print("\nOr run with inline code:")
        print('python minilang.py --code \'func main() { print(42); }\'')
        sys.exit(1)
    
    if sys.argv[1] == "--code":
        if len(sys.argv) < 3:
            print("Please provide code after --code")
            sys.exit(1)
        source = sys.argv[2]
        output_ir = "--ir" in sys.argv
        compile_and_run(source, output_ir)
    else:
        filename = sys.argv[1]
        output_ir = "--ir" in sys.argv
        
        if not os.path.exists(filename):
            print(f"File not found: {filename}")
            sys.exit(1)
        
        with open(filename, "r") as f:
            source = f.read()
        
        compile_and_run(source, output_ir)