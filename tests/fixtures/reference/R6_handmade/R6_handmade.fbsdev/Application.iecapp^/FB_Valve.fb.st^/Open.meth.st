METHOD Open : BOOL
VAR_INPUT
    Pct : INT;
END_VAR

Open := (Pct >= 0) AND (Pct <= 100);
IF Open THEN
    Cmd := Pct;
    Enable := TRUE;
END_IF;
END_METHOD
