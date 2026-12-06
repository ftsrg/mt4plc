FUNCTION_BLOCK TS_Valve EXTENDS CoUnit.FB_TestSuite
VAR_INPUT
    sut : FB_Valve;
END_VAR
VAR_OUTPUT
END_VAR
VAR
END_VAR

Test_InRange();
Test_OverRange();
Test_Disabled();
Test_OpenMethod();

END_FUNCTION_BLOCK
