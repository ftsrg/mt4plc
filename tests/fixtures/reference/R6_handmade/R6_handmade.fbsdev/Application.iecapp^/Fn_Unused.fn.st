FUNCTION Fn_Unused : INT
VAR_INPUT
    A : INT;
    B : INT;
END_VAR

IF (A > B) AND (B <> 0) THEN
    Fn_Unused := A - B;
ELSE
    Fn_Unused := A + B;
END_IF;
END_FUNCTION
