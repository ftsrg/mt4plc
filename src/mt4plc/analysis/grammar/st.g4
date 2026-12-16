// CODESYS Structured Text grammar for mt4plc.
//
// Adapted from the Siemens SCL ANTLR grammar by jc211,
// https://github.com/jc211/Siemens-SCL-Antlr-Grammar (scl.g4), and changed to support
// CODESYS syntax. See NOTICE.

grammar st;

r: block*;

whileStatement
	: 'WHILE' whileCondition 'DO' whileBlockStatements 'END_WHILE'
	;
forStatement
	:  'FOR' forInitialCondition ('TO'|'to') forEndCondition ('BY' forStepCondition)? 'DO' forBlockStatements ('END_FOR'|'End_FOR')
	;
ifStatement
	: 'IF' ifCondition THEN ifBlockStatments  ('ELSIF' ifCondition THEN ifBlockStatments)* (ELSE  ifBlockStatments)? 'END_IF'
	;
whileCondition
	: expr
	;
whileBlockStatements
	:(stat)*
	;
repeatStatement
	: 'REPEAT' (stat)*  'UNTIL' expr 'END_REPEAT'
	;
switchStatement
	:	'CASE'  expr  'OF'  switchBlock+  (ELSE ':'? defualtswitchBlockStatements)? 'END_CASE'
	;

block
	: dataBlock
	| typeBlock
	| fbBlock
	| fcBlock
	| prgBlock
	| methodBlock
	;

dataBlock: 'DATA_BLOCK' blockName dbInstanceName?  (structType (';')?)? nonRetainBlock? 'BEGIN' dbAssignments 'END_DATA_BLOCK';
typeBlock: 'TYPE' blockName  structType ';'? 'END_TYPE';
fbBlock: 'FUNCTION_BLOCK' blockName blockVarDeclarations* blockFunctionality;
fcBlock: 'FUNCTION' blockName ':' function_type blockVarDeclarations* blockFunctionality;
prgBlock: 'PROGRAM' blockName blockVarDeclarations* blockFunctionality ;
methodBlock: 'METHOD' blockName (':' function_type)? blockVarDeclarations* blockFunctionality;

//data_block
blockName: expressionName;
dbInstanceName: expressionName;

structType
	: 'STRUCT' variableDefinitions 'END_STRUCT'
	;

variableDefinitions
	: (variableDefinition? ';')*
	;

variableDefinition
	: expressionName (',' expressionName)* ('AT' weirdThing)? ':' variableType (':=' expr (',' expr)*)?
	| expressionName (',' expressionName)* ('AT' weirdThing)? ':' variableType (':=' '['expr? '('expr')' ']')?
	;
weirdThing: expressionName;

variableType
	: elementaryType
	| arrayType
	| structType
	| udtType
	;

udtType
	: expressionName
	;

elementaryType
	: 'BOOL'
    | 'BIT'
	| 'BYTE'
	| 'CHAR'
	| 'STRING' ('[' constant']')?
	| 'WORD'
	| 'DWORD'
	| 'INT'
	| 'DT'
	| 'DINT'
	| 'REAL'
	| 'TIME'
	| 'DATE'
	| 'TIME_OF_DAY'
	| 'DATE_AND_TIME'
	| 'LDATE'
	| 'LDATE_AND_TIME'
	| 'LDT'
	| 'LINT'
	| 'LREAL'
	| 'LTIME'
	| 'LTIME_OF_DAY'
	| 'LWORD'
	| 'LTOD'
	| 'SINT'
	| 'TOD'
	| 'UDINT'
	| 'UINT'
	| 'ULINT'
	| 'USINT'
	| 'WSTRING'
	;

arrayType
	: 'ARRAY' arrayRange 'OF' variableType
	;

arrayRange
	: '[' ArraySubRange (',' ArraySubRange)* ']'
	;

ArraySubRange
	: (Identifier|[0-9]+) (' ')* DOTDOT (' ')* (Identifier|[0-9]+)
	;
DOTDOT: '..';


dbAssignments
	: (dbAssignment? ';')*
	;

dbAssignment
	: expressionName ':=' ('+'|'-')? constant (',' ('+'|'-')? constant)?
	;

nonRetainBlock
	: 'non_RETAIN' expressionName
	;

blockVarDeclarations
	: blockTempVars
	| blockInOutDeclarations
	| blockInputDeclarations
	| blockOutputDeclarations
	| blockConstDeclarations
	| blockStaticDeclarations
	| blockLabelDeclarations
	;
blockTempVars
	: 'VAR_TEMP' variableDefinitions END_VAR
	;
blockInOutDeclarations
	: 'VAR_IN_OUT' variableDefinitions END_VAR
	;
blockInputDeclarations
	: 'VAR_INPUT' variableDefinitions END_VAR
	;
blockOutputDeclarations
	: 'VAR_OUTPUT' variableDefinitions END_VAR
	;
blockConstDeclarations
	: 'CONST'  (assignmentStatement? ';')* 'END_CONST'
	;
blockStaticDeclarations
	: 'VAR' variableDefinitions END_VAR
	;
blockLabelDeclarations
	: 'LABEL'  (expressionName (',' expressionName)*)? ';'* 'END_LABEL'
	;
blockFunctionality: (stat)*
				  ;
function_type
	: elementaryType
	| udtType
	;


END_VAR:  ('E'|'e') ('N'|'n') ('D'|'d') ('_') ('V'|'v') ('A'|'a') ('R'|'r');


stat
	:ifStatement (';'?)
	| switchStatement (';'?)
	| forStatement (';'?)
	| whileStatement (';'?)
	| repeatStatement (';'?)
	| 'CONTINUE'  ';'
	| 'EXIT'  ';'
	| 'RETURN' ';'
	| 'GOTO' expressionName ';'
	| labelStatment
	| assignmentStatement ';'
	| functionStatement ';'
	| ';'
	;
functionStatement
	: expressionName '(' functionParameterExpression (',' functionParameterExpression)* ')'
	| expressionName '(' expr? ')'
	;
labelStatment
	: expressionName ':'
	;

forInitialCondition
	: assignmentStatement
	| expressionName
	;
forEndCondition
	: expr
	;
forStepCondition
	: expr
	;

forBlockStatements
	:(stat)*
	;


ifCondition
	: expr
	;
ifBlockStatments
	: (stat)*
	;





switchBlock
	:	switchLabel switchBlockStatements
	;
switchLabel
	: switchLabelConstant (',' switchLabelConstant)* ':'
	;
switchLabelConstant
	: expressionName
	| constant
	| ArraySubRange
	;
switchBlockStatements
	: (stat)*
	;
defualtswitchBlockStatements
	: switchBlockStatements
	;


assignmentStatement
	:leftHandAssignment ':=' rightHandAssignment
	;
leftHandAssignment
	: expr
	;
rightHandAssignment
	: expr
	;
expr
    : expressionName '(' functionParameterExpression (',' functionParameterExpression)* ')'
	| expressionName '(' expr? ')' ('.' expr)*
	| expr '**' expr
	| expr '*' expr
	| expr '/' expr
	| expr '+' expr
	| expr '-' expr
	| expr 'MOD' expr
	| expr 'DIV' expr
	| expr '<' expr
	| expr '>' expr
	| expr '<=' expr
	| expr '>=' expr
	| expr '=' expr
	| expr '<>' expr
	| 'NOT' expr
	| expr ('AND'|'&') expr
	| expr 'XOR' expr
	| expr 'OR' expr
	| expressionName
	| constant
	| '+' expr
	| '-' expr
	| '(' expr ')'
	| 'MAX' '(' expr ',' expr (',' expr)* ')'
	| 'MIN' '(' expr ',' expr (',' expr)* ')'
	;



functionParameterExpression
	: expr ':=' expr
	| expr '=>' expr  // mt4plc: output assignment (Q => q), one token, not '=' and '>'
	;

constant
    : BOOLLiteral
    | BITLiteral
    | BYTELiteral
    | CHARLiteral
    | STRINGLiteral
    | WORDLiteral
    | DWORDLiteral
    | INTLiteral
    | DTLiteral
    | DINTLiteral
    | REALLiteral
    | TIMELiteral
    | DATELiteral
    | TIME_OF_DAYLiteral
    | DATE_AND_TIMELiteral
    | LDATELiteral
    | LDATE_AND_TIMELiteral
    | LDTLiteral
    | LINTLiteral
    | LREALLiteral
    | LTIMELiteral
    | LTIME_OF_DAYLiteral
    | LWORDLiteral
    | LTODLiteral
    | SINTLiteral
    | TODLiteral
    | UDINTLiteral
    | UINTLiteral
    | ULINTLiteral
    | USINTLiteral
    | WSTRINGLiteral
    ;



ELSE
	: ('E'|'e') ('L'|'l') ('S'|'s') ('E'|'e')
	;
THEN
	: ('T'|'t') ('H'|'h') ('E'|'e') ('N'|'n')
	;
fragment
Letter
:	[a-zA-Z$_]
|	~[\u0000-\u00FF\uD800-\uDBFF]
|	[\uD800-\uDBFF] [\uDC00-\uDFFF]
;

fragment
LetterOrDigit
:	[a-zA-Z0-9$_]
|	~[\u0000-\u00FF\uD800-\uDBFF]
|	[\uD800-\uDBFF] [\uDC00-\uDFFF]
;


BOOLLiteral
	:	('F'|'f') ('A'|'a') ('L'|'l') ('S'|'s') ('E'|'e')
	|	('T'|'t') ('R'|'r') ('U'|'u') ('E'|'e')
	|	'BOOL#0'
	|	'BOOL#1'
	;

BYTELiteral
	: BYTELiteralID '#16#' HexDigits
	| BYTELiteralID '#' [0-9]+
	| BYTELiteralID '#2#' BinaryDigits
	| BYTELiteralID '#' CHARLiteral
	;
CHARLiteral
	:	'\'' SingleCharacter '\''
	|	'\'' EscapeSequence '\''
	|	'CHAR#' [0-9]+
	;
STRINGLiteral
	:	'\'' StringCharacters? '\''
	;

WORDLiteral
	: WORDLiteralID '#16#' HexDigits
	| WORDLiteralID	'#8#' OctalDigits
	| '8#' OctalDigits
	| WORDLiteralID '#2#' BinaryDigits
	| WORDLiteralID '#' [0-9]+
	;
DWORDLiteral
	: DWORDLiteralID '#16#' HexDigits
	| DWORDLiteralID	'#8#' OctalDigits
	| '8#' OctalDigits
	| DWORDLiteralID '#2#' BinaryDigits
	| DWORDLiteralID '#' [0-9]+
	| 'L#' Sign? HexDigits
	;
POINTERLiteral
	:'16#' HexDigits
	|'16#' Digits
	;
INTLiteral
	: [0-9]+
	| INTLiteralID '#16#' HexDigits
	| INTLiteralID '#' Sign? [0-9]+
	| INTLiteralID '#2#' BinaryDigits
	| INTLiteralID '#8#' OctalDigits
	;
DINTLiteral
	: DINTLiteralID '#16#' HexDigits
	| DINTLiteralID '#'[0-9]+
	| DINTLiteralID '#2#' BinaryDigits
	| DINTLiteralID '#8#' OctalDigits
	;
REALLiteral
	:  DecimalFloatingPointLiteral
	|  DecimalFloatingPointLiteral (('e'|'E') Sign? DecimalFloatingPointLiteral)?
	| REALLiteralID '#' Sign? DecimalFloatingPointLiteral
	| REALLiteralID '#' Sign? DecimalFloatingPointLiteral (('e'|'E') Sign? DecimalFloatingPointLiteral)
	;

TIMELiteral
	: TIMELiteralID '#' (DecimalFloatingPointLiteral ('d'|'D'))? (DecimalFloatingPointLiteral ('h'|'H'))? (DecimalFloatingPointLiteral ('m'|'M'))? (DecimalFloatingPointLiteral ('s'|'S'))? (DecimalFloatingPointLiteral ('ms'|'MS'))?
	;

DATELiteral
	: DATELiteralID '#' Digits '-' Digits '-' Digits
	;

TIME_OF_DAYLiteral
	: TIME_OF_DAYLiteralID '#' (DecimalFloatingPointLiteral ':')  (DecimalFloatingPointLiteral ':')  (DecimalFloatingPointLiteral)
	;

DATE_AND_TIMELiteral
	: DATE_AND_TIMELiteralID '#' Digits '-' Digits '-' Digits '-' Digits ':' Digits ':' DecimalFloatingPointLiteral
	;

GLOBALBOOLLiteral
	: 'M' Digits '.' Digit
	;

BITLiteral
 : BITLiteralID '#' [0-1]+
 ;

DTLiteral
 : DTLiteralID '#' Digits '-' Digits '-' Digits '-' Digits ':' Digits
 ;

LDATELiteral
 : LDATELiteralID '#' Digits '-' Digits '-' Digits
 ;

LDATE_AND_TIMELiteral
 : LDATE_AND_TIMELiteralID '#' Digits '-' Digits '-' Digits '-' Digits ':' Digits ':' DecimalFloatingPointLiteral
 ;

LDTLiteral
 : LDTLiteralID '#' Digits '-' Digits '-' Digits '-' Digits ':' Digits ':' DecimalFloatingPointLiteral
 ;

LINTLiteral
    : LINTLiteralID '#'  HexDigits
    | LINTLiteralID '#'[0-9]+
    | LINTLiteralID '#2#' BinaryDigits
    | LINTLiteralID '#8#' OctalDigits
 ;

LREALLiteral
	:  DecimalFloatingPointLiteral
	|  DecimalFloatingPointLiteral (('e'|'E') Sign? DecimalFloatingPointLiteral)?
	| LREALLiteralID '#' Sign? DecimalFloatingPointLiteral
	| LREALLiteralID '#' Sign? DecimalFloatingPointLiteral (('e'|'E') Sign? DecimalFloatingPointLiteral)
 ;

LTIMELiteral
 : TIMELiteralID '#' (DecimalFloatingPointLiteral ('d'|'D'))? (DecimalFloatingPointLiteral ('h'|'H'))? (DecimalFloatingPointLiteral ('m'|'M'))? (DecimalFloatingPointLiteral ('s'|'S'))? (DecimalFloatingPointLiteral ('ms'|'MS'))? (DecimalFloatingPointLiteral ('ns'|'NS'))?
 ;

LTIME_OF_DAYLiteral
 : LTIME_OF_DAYLiteralID '#' (Digits ':')  (Digits ':')  (DecimalFloatingPointLiteral)
 ;

LWORDLiteral
 : LWORDLiteralID '#' [0-9]+
 ;

LTODLiteral
 : LTODLiteralID '#' (DecimalFloatingPointLiteral ':')  (DecimalFloatingPointLiteral ':')  (DecimalFloatingPointLiteral)
 ;

SINTLiteral
 : SINTLiteralID '#' [0-9]+
 ;

TODLiteral
 : TODLiteralID '#' (DecimalFloatingPointLiteral ':')  (DecimalFloatingPointLiteral ':')  (DecimalFloatingPointLiteral)
 ;

UDINTLiteral
    : UDINTLiteralID '#'  HexDigits
    | UDINTLiteralID '#'[0-9]+
    | UDINTLiteralID '#2#' BinaryDigits
    | UDINTLiteralID '#8#' OctalDigits
 ;

UINTLiteral
    : UINTLiteralID '#'  HexDigits
    | UINTLiteralID '#'[0-9]+
    | UINTLiteralID '#2#' BinaryDigits
    | UINTLiteralID '#8#' OctalDigits
 ;

ULINTLiteral
    : ULINTLiteralID '#'  HexDigits
    | ULINTLiteralID '#'[0-9]+
    | ULINTLiteralID '#2#' BinaryDigits
    | ULINTLiteralID '#8#' OctalDigits
 ;

USINTLiteral
    : USINTLiteralID '#'  HexDigits
    | USINTLiteralID '#'[0-9]+
    | USINTLiteralID '#2#' BinaryDigits
    | USINTLiteralID '#8#' OctalDigits
 ;

WSTRINGLiteral
 : WSTRINGLiteralID '#' '\'' StringCharacters? '\''
 | WSTRINGLiteralID '#' '"' WStringCharacters? '"'
 | '"' WStringCharacters? '"'
 ;

fragment
DATELiteralID
	: ('D'|'d')
	| ('D'|'d') ('A'|'a') ('T'|'t') ('E'|'e')
	;

fragment
BYTELiteralID
	: ('B'|'b')
	| ('B'|'b') ('Y'|'y') ('T'|'t') ('E'|'e')
	;

fragment
INTLiteralID
	: ('I'|'i') ('N'|'n') ('T'|'t')
	;

fragment
DINTLiteralID
	: ('D'|'d') ('I'|'i') ('N'|'n') ('T'|'t')
	;
fragment
WORDLiteralID
	: ('W'|'w') ('O'|'o') ('R'|'r') ('D'|'d')
	| ('W'|'w')
	;
fragment
DWORDLiteralID
	: ('D'|'d') ('W'|'w') ('O'|'o') ('R'|'r') ('D'|'d')
	| ('D'|'d') ('W'|'w')
	;

fragment
REALLiteralID
	: ('R'|'r') ('E'|'e') ('A'|'a') ('L'|'l')
	;

fragment
TIME_OF_DAYLiteralID
	: ('TOD')
	| ('TIME_OF_DAY')
	;

fragment
TIMELiteralID
	: ('T'|'t') ('I'|'i') ('M'|'m') ('E'|'e')
	| ('T'|'t')
	;

fragment
DATE_AND_TIMELiteralID
	: 'DT'
	| 'DATE_AND_TIME'
	;

fragment
DecimalFloatingPointLiteral
	:	Digits '.' Digits?
	| Digits
	| [0-9]+ (('e'|'E') [0-9]+)?
	;

fragment
BITLiteralID
 : ('B'|'b') ('I'|'i') ('T'|'t')
 ;

fragment
DTLiteralID
 : ('D'|'d') ('T'|'t')
 ;

fragment
LDATELiteralID
 : ('L'|'l') ('D'|'d') ('A'|'a') ('T'|'t') ('E'|'e')
 ;

fragment
LDATE_AND_TIMELiteralID
 : ('L'|'l') ('D'|'d') ('A'|'a') ('T'|'t') ('E'|'e') ('_'|'A'|'a') ('N'|'n') ('D'|'d') ('_'|'T'|'t') ('I'|'i') ('M'|'m') ('E'|'e')
 ;

fragment
LDTLiteralID
 : ('L'|'l') ('D'|'d') ('T'|'t')
 ;

fragment
LINTLiteralID
 : ('L'|'l') ('I'|'i') ('N'|'n') ('T'|'t')
 ;

fragment
LREALLiteralID
 : ('L'|'l') ('R'|'r') ('E'|'e') ('A'|'a') ('L'|'l')
 ;

fragment
LTIMELiteralID
 : ('L'|'l') ('T'|'t') ('I'|'i') ('M'|'m') ('E'|'e')
 ;

fragment
LTIME_OF_DAYLiteralID
 : ('L'|'l') ('T'|'t') ('I'|'i') ('M'|'m') ('E'|'e') ('_'|'O'|'o') ('F'|'f') ('_'|'D'|'d') ('A'|'a') ('Y'|'y')
 ;

fragment
LWORDLiteralID
 : ('L'|'l') ('W'|'w') ('O'|'o') ('R'|'r') ('D'|'d')
 ;

fragment
LTODLiteralID
 : ('L'|'l') ('T'|'t') ('O'|'o') ('D'|'d')
 ;

fragment
SINTLiteralID
 : ('S'|'s') ('I'|'i') ('N'|'n') ('T'|'t')
 ;

fragment
TODLiteralID
 : ('T'|'t') ('O'|'o') ('D'|'d')
 ;

fragment
UDINTLiteralID
 : ('U'|'u') ('D'|'d') ('I'|'i') ('N'|'n') ('T'|'t')
 ;

fragment
UINTLiteralID
 : ('U'|'u') ('I'|'i') ('N'|'n') ('T'|'t')
 ;

fragment
ULINTLiteralID
 : ('U'|'u') ('L'|'l') ('I'|'i') ('N'|'n') ('T'|'t')
 ;

fragment
USINTLiteralID
 : ('U'|'u') ('S'|'s') ('I'|'i') ('N'|'n') ('T'|'t')
 ;

fragment
WSTRINGLiteralID
 : ('W'|'w') ('S'|'s') ('T'|'t') ('R'|'r') ('I'|'i') ('N'|'n') ('G'|'g')
 ;

fragment
Digits
	:	Digit (DigitsAndUnderscores? Digit)?
	;

fragment
Digit
	:	'0'
	|	NonZeroDigit
	;

fragment
SignedInteger
	:	Sign? Digits
	;

fragment
Sign
	:	[+-]
	;

fragment
NonZeroDigit
	:	[1-9]
	;

fragment
DigitsAndUnderscores
	:	DigitOrUnderscore+
	;

fragment
DigitOrUnderscore
	:	Digit
	|	'_'
	;

fragment
HexDigits
	:	HexDigit (HexDigitsAndUnderscores? HexDigit)?
	;

fragment
HexDigit
	:	[0-9a-fA-F]
	;

fragment
HexDigitsAndUnderscores
	:	HexDigitOrUnderscore+
	;

fragment
HexDigitOrUnderscore
	:	HexDigit
	|	'_'
	;

fragment
OctalDigits
	:	OctalDigit (OctalDigitsAndUnderscores? OctalDigit)?
	;

fragment
OctalDigit
	:	[0-7]
	;

fragment
OctalDigitsAndUnderscores
	:	OctalDigitOrUnderscore+
	;

fragment
OctalDigitOrUnderscore
	:	OctalDigit
	|	'_'
	;

BinaryDigits
	:	BinaryDigit (BinaryDigitsAndUnderscores? BinaryDigit)?
	;

fragment
BinaryDigit
	:	[01]
	;

fragment
BinaryDigitsAndUnderscores
	:	BinaryDigitOrUnderscore+
	;

fragment
BinaryDigitOrUnderscore
	:	BinaryDigit
	|	'_'
	;



fragment
StringCharacters
	:	StringCharacter+
	;

// mt4plc: strings follow IEC 61131-3. '$' escapes the next character ($$, $', $", $L, $N, $P,
// $R, $T; in $hh / $hhhh the hex digits after the escaped one are ordinary characters). A
// backslash is an ordinary character. A string does not continue over a line break.
fragment
StringCharacter
	:	~['$\r\n]
	|	EscapeSequence
	;
fragment
WStringCharacters
	:	WStringCharacter+
	;
fragment
WStringCharacter
	:	~["$\r\n]
	|	EscapeSequence
	;
fragment
SingleCharacter
	:	~['$\r\n]
	;
fragment
EscapeSequence
	:	'$' ~[\r\n]
	;
expressionName
:	Identifier identifierIndex?
|	ambiguousName '.' Identifier identifierIndex?
;
ambiguousName
:	Identifier identifierIndex?
|	ambiguousName '.' Identifier identifierIndex?
;

identifierIndex
:	'[' identifierIndexValue (',' identifierIndexValue)* ']'
;

identifierIndexValue
: INTLiteral
| expressionName
| expr
;

// mt4plc: no quoted identifier ("abc" is a WSTRING literal in CODESYS).
Identifier
:	Letter LetterOrDigit*
;


//
// Whitespace and comments
//

WS  :  [ \t\r\n\u000C]+ -> skip
    ;

COMMENT
    :   '(*' (COMMENT | .)*?  '*)' ->skip
    ;

LINE_COMMENT
    :   '//' ~[\r\n]* -> skip
    ;
// mt4plc: a pragma is '{' ... '}', also over several lines. (The old grammar skipped the rest of
// the line from '{' or from any word starting with TITLE, VERSION, FAMILY, AUTHOR, NAME,
// NON_RETAIN or UNLINKED; those words are ordinary identifiers now.)
PRAGMA
    :   '{' .*? '}' -> skip
    ;