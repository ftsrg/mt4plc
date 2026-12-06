FUNCTION_BLOCK FB_Valve
VAR_INPUT
    Cmd : INT;
    Enable : BOOL;
    Ramp : TIME;
END_VAR
VAR_OUTPUT
    Position : INT;
    Clipped : INT;
    Alarm : BOOL;
    Settle : TIME;
END_VAR

Position := Fn_Clamp(Cmd, 0, 100);
IF NOT Enable THEN
    Position := 0;
END_IF;
Clipped := Cmd - Position;
Alarm := Enable AND (Cmd > 100);
Settle := Ramp + T#50MS;
END_FUNCTION_BLOCK
