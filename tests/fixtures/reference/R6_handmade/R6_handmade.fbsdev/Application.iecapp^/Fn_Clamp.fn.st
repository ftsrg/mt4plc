FUNCTION Fn_Clamp : INT
VAR_INPUT
    X : INT;
    Lo : INT;
    Hi : INT;
END_VAR

IF (X < Lo) OR (Hi < Lo) THEN
    Fn_Clamp := Lo;
ELSIF X > Hi THEN
    Fn_Clamp := Hi;
ELSE
    Fn_Clamp := X;
END_IF;
END_FUNCTION
