FUNCTION_BLOCK FB_Pump
VAR_INPUT
    Demand : INT;
    Run : BOOL;
END_VAR
VAR_OUTPUT
    Speed : INT;
    Flowing : BOOL;
END_VAR
VAR
    Valve : FB_Valve;
END_VAR

Speed := Fn_Clamp(Demand, 10, 100);
Valve(Cmd := Speed, Enable := Run, Ramp := T#0MS);
Flowing := Valve.IsOpen AND (Speed >= 20);
END_FUNCTION_BLOCK
