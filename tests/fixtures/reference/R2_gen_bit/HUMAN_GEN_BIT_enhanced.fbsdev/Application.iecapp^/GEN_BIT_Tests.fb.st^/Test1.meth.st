METHOD Test1
VAR_INPUT
END_VAR

CoUnit.TEST('Test1');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);

// --- Cycle 0 (state0) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#0000000F;
sut.IN1 := DWORD#16#0000000A;
sut.IN2 := DWORD#16#00000005;
sut.IN3 := DWORD#16#00000000;
sut.CLK := TRUE;
sut.STEPS := 3;
sut.REP := 0;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(TRUE, sut.Q0, 'Test1 [state0] failed for Q0');
AssertEquals_BOOL(FALSE, sut.Q1, 'Test1 [state0] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test1 [state0] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test1 [state0] failed for Q3');
AssertEquals_INT(1, sut.CNT, 'Test1 [state0] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test1 [state0] failed for RUN');

// --- Cycle 1 (state1) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#00000000;
sut.IN1 := DWORD#16#00000000;
sut.IN2 := DWORD#16#00000000;
sut.IN3 := DWORD#16#FFFFFFFF;
sut.CLK := FALSE;
sut.STEPS := 3;
sut.REP := 0;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(TRUE, sut.Q0, 'Test1 [state1] failed for Q0');
AssertEquals_BOOL(FALSE, sut.Q1, 'Test1 [state1] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test1 [state1] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test1 [state1] failed for Q3');
AssertEquals_INT(1, sut.CNT, 'Test1 [state1] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test1 [state1] failed for RUN');

CoUnit.TEST_FINISHED();

END_METHOD
