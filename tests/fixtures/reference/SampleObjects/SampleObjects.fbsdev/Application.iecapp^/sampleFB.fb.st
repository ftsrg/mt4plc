FUNCTION_BLOCK sampleFB
VAR_INPUT
    request : INT;
    mode : sampleEnumeration;
END_VAR
VAR_OUTPUT
    result : sampleAlias;
    data : sampleStructure;
END_VAR
VAR
    raw : sampleUnion;
END_VAR

IF sampleGVL.enabled AND mode = sampleEnumeration.running THEN
    IF request > sampleGVL.maxRequest THEN
        result := sampleGVL.maxRequest;
    ELSE
        result := request + sampleGVL.step;
    END_IF
    data.count := data.count + 1;
    data.total := data.total + result;
    data.active := result >= sampleGVL.step;
ELSE
    result := 0;
    data.active := FALSE;
END_IF
raw.asInt := result;

END_FUNCTION_BLOCK
