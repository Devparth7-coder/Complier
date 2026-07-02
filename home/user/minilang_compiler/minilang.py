#!/usr/bin/env python3
"""
MiniLang Compiler - Working version
A complete compiler targeting LLVM IR
"""

import sys
import os
from dataclasses import dataclass
from typing import List, Optional, Union, Dict
from enum import Enum, auto

from lark import Lark, Transformer, Token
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

# ====================== AST ======================

class TypeKind(Enum):
    INT = auto()
    FLOAT = auto()
    BOOL = auto()
    VOID = auto()

@dataclass
class Type:
    kind: TypeKind
    def __str__(self): return self.kind.name.lower()

INT = Type(TypeKind.INT)
FLOAT = Type(TypeKind.FLOAT)
BOOL = Type(TypeKind.BOOL)
VOID = Type(TypeKind.VOID)

@dataclass
class Program: items: List
@dataclass
class FuncDef: name: str; params: list; ret: Type; body: list
@dataclass
class Let: name: str; typ: Type; value
@dataclass
class If: cond; then_body: list; else_body: Optional[list] = None
@dataclass
class While: cond; body: list
@dataclass
class Return: value = None
@dataclass
class Print: value
@dataclass
class ExprStmt: expr
@dataclass
class Block: stmts: list
@dataclass
class BinOp: left; op: str; right
@dataclass
class Unary: op: str; operand
@dataclass
class Call: name: str; args: list
@dataclass
class Var: name: str
@dataclass
class Num: value: Union[int, float]; typ: Type
@dataclass
class Bool: value: bool

# ====================== PARSER ======================

class MiniTransformer(Transformer):
    def start(self, items): return Program(items)
    def program(self, items): return items
    def statement(self, items): return items[0]

    def let_stmt(self, items):
        name = items[0].value if isinstance(items[0], Token) else str(items[0])
        return Let(name, items[1], items[2])

    def if_stmt(self, items):
        return If(items[0], items[1], items[2] if len(items) > 2 else None)

    def while_stmt(self, items): return While(items[0], items[1])
    def return_stmt(self, items): return Return(items[0] if items else None)
    def print_stmt(self, items): return Print(items[0])
    def expr_stmt(self, items): return ExprStmt(items[0])
    def block_stmt(self, items): return Block(items)

    def func_def(self, items):
        name = items[0].value if isinstance(items[0], Token) else str(items[0])
        params = []
        ret = VOID
        body = items[-1]
        i = 1
        if isinstance(items[i], list):
            params = items[i]
            i += 1
        if isinstance(items[i], Type):
            ret = items[i]
            i += 1
        return FuncDef(name, params, ret, body)

    def params(self, items): return items
    def param(self, items): 
        name = items[0].value if isinstance(items[0], Token) else str(items[0])
        return (name, items[1])
    
    def type_(self, items):
        t = items[0].value
        return {"int": INT, "float": FLOAT, "bool": BOOL, "void": VOID}[t]
    
    def block(self, items): return items

    def expr(self, items): return items[0]
    def logical_or(self, items): return self._bin(items)
    def logical_and(self, items): return self._bin(items)
    def equality(self, items): return self._bin(items)
    def comparison(self, items): return self._bin(items)
    def term(self, items): return self._bin(items)
    def factor(self, items): return self._bin(items)

    def _bin(self, items):
        if len(items) == 1: return items[0]
        left = items[0]
        for j in range(1, len(items), 2):
            left = BinOp(left, items[j].value, items[j+1])
        return left

    def unary(self, items):
        if len(items) == 1: return items[0]
        return Unary(items[0].value, items[1])

    def primary(self, items): return items[0]
    
    def call_expr(self, items):
        name = items[0].value if isinstance(items[0], Token) else str(items[0])
        return Call(name, items[1] if len(items) > 1 else [])
    
    def args(self, items): return items

    def NUMBER(self, t):
        if "." in t.value:
            return Num(float(t.value), FLOAT)
        return Num(int(t.value), INT)
    
    def NAME(self, t): 
        if isinstance(t, Token):
            return t.value
        return str(t)
    
    def true(self, _): return Bool(True)
    def false(self, _): return Bool(False)

# ====================== CODEGEN ======================

class CodeGen:
    def __init__(self):
        self.module = ir.Module("minilang")
        self.builder = None
        self.func = None
        self.vars = {}
        self.funcs = {}
        self.ret_type = None

        self.i32 = ir.IntType(32)
        self.f32 = ir.FloatType()
        self.i1 = ir.IntType(1)
        self.void = ir.VoidType()
        self.printf = None

    def llvm_type(self, t: Type):
        return {TypeKind.INT: self.i32, TypeKind.FLOAT: self.f32,
                TypeKind.BOOL: self.i1, TypeKind.VOID: self.void}[t.kind]

    def get_printf(self):
        if self.printf: return self.printf
        ty = ir.FunctionType(self.i32, [ir.PointerType(ir.IntType(8))], var_arg=True)
        self.printf = ir.Function(self.module, ty, "printf")
        return self.printf

    def generate(self, prog: Program) -> ir.Module:
        for item in prog.items:
            if isinstance(item, FuncDef):
                self._declare_func(item)
        for item in prog.items:
            if isinstance(item, FuncDef):
                self._gen_func(item)
        if "main" not in self.funcs:
            self._create_main(prog)
        return self.module

    def _declare_func(self, fd: FuncDef):
        ptypes = [self.llvm_type(p[1]) for p in fd.params]
        fty = ir.FunctionType(self.llvm_type(fd.ret), ptypes)
        f = ir.Function(self.module, fty, fd.name)
        self.funcs[fd.name] = f
        for i, (n, _) in enumerate(fd.params):
            f.args[i].name = n

    def _gen_func(self, fd: FuncDef):
        f = self.funcs[fd.name]
        self.func = f
        self.ret_type = fd.ret
        self.vars = {}

        entry = f.append_basic_block("entry")
        self.builder = ir.IRBuilder(entry)

        for i, (name, typ) in enumerate(fd.params):
            alloca = self.builder.alloca(self.llvm_type(typ), name=name)
            self.builder.store(f.args[i], alloca)
            self.vars[name] = alloca

        for stmt in fd.body:
            self._gen_stmt(stmt)

        if fd.ret.kind == TypeKind.VOID and not self.builder.block.is_terminated:
            self.builder.ret_void()

        self.builder = None
        self.func = None

    def _create_main(self, prog: Program):
        main = ir.Function(self.module, ir.FunctionType(self.i32, []), "main")
        entry = main.append_basic_block("entry")
        self.builder = ir.IRBuilder(entry)
        self.func = main
        self.vars = {}
        self.ret_type = INT

        for item in prog.items:
            if not isinstance(item, FuncDef):
                self._gen_stmt(item)

        self.builder.ret(ir.Constant(self.i32, 0))
        self.builder = None

    def _gen_stmt(self, stmt):
        if isinstance(stmt, Let): self._gen_let(stmt)
        elif isinstance(stmt, If): self._gen_if(stmt)
        elif isinstance(stmt, While): self._gen_while(stmt)
        elif isinstance(stmt, Return): self._gen_return(stmt)
        elif isinstance(stmt, Print): self._gen_print(stmt)
        elif isinstance(stmt, ExprStmt): self._gen_expr(stmt.expr)
        elif isinstance(stmt, Block):
            for s in stmt.stmts: self._gen_stmt(s)

    def _gen_let(self, stmt: Let):
        alloca = self.builder.alloca(self.llvm_type(stmt.typ), name=stmt.name)
        val = self._gen_expr(stmt.value)
        val = self._cast(val, stmt.typ)
        self.builder.store(val, alloca)
        self.vars[stmt.name] = alloca

    def _cast(self, val, target: Type):
        if target.kind == TypeKind.INT and isinstance(val.type, ir.FloatType):
            return self.builder.fptosi(val, self.i32)
        if target.kind == TypeKind.FLOAT and isinstance(val.type, ir.IntType):
            return self.builder.sitofp(val, self.f32)
        return val

    def _gen_if(self, stmt: If):
        cond = self._to_bool(self._gen_expr(stmt.cond))
        then_b = self.func.append_basic_block("then")
        else_b = self.func.append_basic_block("else") if stmt.else_body else None
        merge = self.func.append_basic_block("merge")

        if stmt.else_body:
            self.builder.cbranch(cond, then_b, else_b)
        else:
            self.builder.cbranch(cond, then_b, merge)

        self.builder.position_at_end(then_b)
        for s in stmt.then_body: self._gen_stmt(s)
        if not self.builder.block.is_terminated: self.builder.branch(merge)

        if stmt.else_body:
            self.builder.position_at_end(else_b)
            for s in stmt.else_body: self._gen_stmt(s)
            if not self.builder.block.is_terminated: self.builder.branch(merge)

        self.builder.position_at_end(merge)

    def _gen_while(self, stmt: While):
        cond_b = self.func.append_basic_block("cond")
        body_b = self.func.append_basic_block("body")
        end_b = self.func.append_basic_block("end")

        self.builder.branch(cond_b)
        self.builder.position_at_end(cond_b)
        self.builder.cbranch(self._to_bool(self._gen_expr(stmt.cond)), body_b, end_b)

        self.builder.position_at_end(body_b)
        for s in stmt.body: self._gen_stmt(s)
        if not self.builder.block.is_terminated: self.builder.branch(cond_b)

        self.builder.position_at_end(end_b)

    def _gen_return(self, stmt: Return):
        if stmt.value is None:
            self.builder.ret_void()
        else:
            val = self._cast(self._gen_expr(stmt.value), self.ret_type)
            self.builder.ret(val)

    def _gen_print(self, stmt: Print):
        val = self._gen_expr(stmt.value)
        printf = self.get_printf()
        fmt = ir.Constant(ir.ArrayType(ir.IntType(8), 4), 
                          bytearray(b"%d\n\0" if isinstance(val.type, ir.IntType) else b"%f\n\0"))
        fmt_ptr = self.builder.bitcast(self.builder.alloca(fmt.type), ir.PointerType(ir.IntType(8)))
        self.builder.store(fmt, fmt_ptr)
        self.builder.call(printf, [fmt_ptr, val])

    def _gen_expr(self, expr):
        if isinstance(expr, Num):
            return ir.Constant(self.i32 if expr.typ.kind == TypeKind.INT else self.f32, expr.value)
        if isinstance(expr, Bool):
            return ir.Constant(self.i1, 1 if expr.value else 0)
        if isinstance(expr, Var):
            return self.builder.load(self.vars[expr.name])
        if isinstance(expr, BinOp): return self._gen_bin(expr)
        if isinstance(expr, Unary): return self._gen_unary(expr)
        if isinstance(expr, Call): return self._gen_call(expr)
        raise Exception(f"Bad expr: {expr}")

    def _gen_bin(self, expr: BinOp):
        l = self._gen_expr(expr.left)
        r = self._gen_expr(expr.right)
        if isinstance(l.type, ir.IntType) and isinstance(r.type, ir.FloatType):
            l = self.builder.sitofp(l, self.f32)
        elif isinstance(l.type, ir.FloatType) and isinstance(r.type, ir.IntType):
            r = self.builder.sitofp(r, self.f32)
        is_f = isinstance(l.type, ir.FloatType)
        op = expr.op
        if op == "+": return self.builder.fadd(l, r) if is_f else self.builder.add(l, r)
        if op == "-": return self.builder.fsub(l, r) if is_f else self.builder.sub(l, r)
        if op == "*": return self.builder.fmul(l, r) if is_f else self.builder.mul(l, r)
        if op == "/": return self.builder.fdiv(l, r) if is_f else self.builder.sdiv(l, r)
        if op == "%": return self.builder.frem(l, r) if is_f else self.builder.srem(l, r)
        if op in ["==","!=","<",">","<=",">="]:
            return self.builder.fcmp_ordered(op, l, r) if is_f else self.builder.icmp_signed(op, l, r)
        if op == "&&":
            return self.builder.and_(self._to_bool(l), self._to_bool(r))
        if op == "||":
            return self.builder.or_(self._to_bool(l), self._to_bool(r))
        raise Exception(f"Bad op {op}")

    def _gen_unary(self, expr: Unary):
        v = self._gen_expr(expr.operand)
        if expr.op == "-":
            return self.builder.fsub(ir.Constant(self.f32, 0), v) if isinstance(v.type, ir.FloatType) else self.builder.sub(ir.Constant(self.i32, 0), v)
        if expr.op == "!":
            return self.builder.not_(self._to_bool(v))
        return v

    def _gen_call(self, expr: Call):
        f = self.funcs[expr.name]
        args = [self._gen_expr(a) for a in expr.args]
        return self.builder.call(f, args)

    def _to_bool(self, v):
        if isinstance(v.type, ir.IntType) and v.type.width == 1: return v
        if isinstance(v.type, ir.IntType): return self.builder.icmp_signed("!=", v, ir.Constant(v.type, 0))
        if isinstance(v.type, ir.FloatType): return self.builder.fcmp_ordered("!=", v, ir.Constant(self.f32, 0))
        return v

# ====================== MAIN ======================

def compile_and_run(source: str, show_ir=False):
    parser = Lark(GRAMMAR, parser="lalr", transformer=MiniTransformer())
    try:
        ast = parser.parse(source)
    except Exception as e:
        print("Parse Error:", e)
        return

    cg = CodeGen()
    try:
        mod = cg.generate(ast)
    except Exception as e:
        print("Codegen Error:", e)
        import traceback; traceback.print_exc()
        return

    if show_ir:
        print(mod)
        return

    llvm.initialize()
    llvm.initialize_native_target()
    llvm.initialize_native_asmprinter()

    tm = llvm.Target.from_default_triple().create_target_machine()
    llvm_mod = llvm.parse_assembly(str(mod))
    llvm_mod.verify()
    engine = llvm.create_mcjit_compiler(llvm_mod, tm)

    main_ptr = engine.get_function_address("main")
    if main_ptr == 0:
        print("No main function")
        return

    from ctypes import CFUNCTYPE
    result = CFUNCTYPE(ctypes.c_int)(main_ptr)()
    print(f"\nExited with code: {result}")

if __name__ == "__main__":
    import ctypes
    if len(sys.argv) < 2:
        print("MiniLang Compiler")
        print("Usage: python minilang.py file.mlang [--ir]")
        print("   or: python minilang.py --code 'func main(){print(42);}'")
        sys.exit(1)
    if sys.argv[1] == "--code":
        compile_and_run(sys.argv[2], "--ir" in sys.argv)
    else:
        with open(sys.argv[1]) as f:
            compile_and_run(f.read(), "--ir" in sys.argv)