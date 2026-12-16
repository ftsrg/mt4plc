METHOD Test5
VAR_INPUT
END_VAR

CoUnit.TEST('Test5');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.IN0 := DWORD#16#FFFFFFFF;
sut.IN1 := DWORD#16#80000000;
sut.IN2 := DWORD#16#7FFFFFFF;
sut.IN3 := DWORD#16#00000000;
sut.CLK := TRUE;
sut.STEPS := 32767;
sut.REP := 32767;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(TRUE, sut.Q0, 'Test5 failed for Q0');
AssertEquals_BOOL(FALSE, sut.Q1, 'Test5 failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test5 failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test5 failed for Q3');
AssertEquals_INT(1, sut.CNT, 'Test5 failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test5 failed for RUN');

CoUnit.TEST_FINISHED();

END_METHOD
