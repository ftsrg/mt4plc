METHOD Test9
VAR_INPUT
END_VAR

CoUnit.TEST('Test9');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.IN0 := DWORD#16#FFFFFFFF;
sut.IN1 := DWORD#16#FFFFFFFF;
sut.IN2 := DWORD#16#FFFFFFFF;
sut.IN3 := DWORD#16#FFFFFFFF;
sut.CLK := TRUE;
sut.STEPS := 1;
sut.REP := -32768;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test9 failed for Q0');
AssertEquals_BOOL(FALSE, sut.Q1, 'Test9 failed for Q1');
AssertEquals_BOOL(FALSE, sut.Q2, 'Test9 failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test9 failed for Q3');
AssertEquals_INT(0, sut.CNT, 'Test9 failed for CNT');
AssertEquals_BOOL(FALSE, sut.RUN, 'Test9 failed for RUN');

CoUnit.TEST_FINISHED();

END_METHOD
