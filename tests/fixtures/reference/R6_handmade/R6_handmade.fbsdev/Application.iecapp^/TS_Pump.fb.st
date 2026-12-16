FUNCTION_BLOCK TS_Pump EXTENDS CoUnit.FB_TestSuite
VAR_INPUT
    sut : FB_Pump;
END_VAR
VAR_OUTPUT
END_VAR
VAR
END_VAR

Test_LowDemand();
Test_MinFlow();
Test_Stopped();

END_FUNCTION_BLOCK
