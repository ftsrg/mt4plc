PROGRAM PLC_PRG
VAR
    fb : sampleFB;
    counter : INT;
    state : sampleEnumeration := sampleEnumeration.idle;
END_VAR

counter := counter + 1;
IF counter > 10 THEN
    state := sampleEnumeration.running;
END_IF
fb(request := counter * 3, mode := state);

END_PROGRAM
