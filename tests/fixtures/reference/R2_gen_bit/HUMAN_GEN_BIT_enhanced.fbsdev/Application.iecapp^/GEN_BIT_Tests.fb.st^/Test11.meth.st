METHOD Test11
VAR_INPUT
END_VAR

CoUnit.TEST('Test11');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);

// --- Cycle 0 (state0) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#00000000;
sut.IN1 := DWORD#16#00000001;
sut.IN2 := DWORD#16#00000002;
sut.IN3 := DWORD#16#00000003;
sut.CLK := TRUE;
sut.STEPS := 1;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test11 [state0] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test11 [state0] failed for Q1');
AssertEquals_BOOL(FALSE, sut.Q2, 'Test11 [state0] failed for Q2');
AssertEquals_BOOL(TRUE, sut.Q3, 'Test11 [state0] failed for Q3');
AssertEquals_INT(1, sut.CNT, 'Test11 [state0] failed for CNT');
AssertEquals_BOOL(FALSE, sut.RUN, 'Test11 [state0] failed for RUN');

// --- Cycle 1 (state1) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#FFFFFFFF;
sut.IN1 := DWORD#16#FFFFFFFF;
sut.IN2 := DWORD#16#FFFFFFFF;
sut.IN3 := DWORD#16#FFFFFFFF;
sut.CLK := TRUE;
sut.STEPS := 1;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test11 [state1] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test11 [state1] failed for Q1');
AssertEquals_BOOL(FALSE, sut.Q2, 'Test11 [state1] failed for Q2');
AssertEquals_BOOL(TRUE, sut.Q3, 'Test11 [state1] failed for Q3');
AssertEquals_INT(1, sut.CNT, 'Test11 [state1] failed for CNT');
AssertEquals_BOOL(FALSE, sut.RUN, 'Test11 [state1] failed for RUN');

CoUnit.TEST_FINISHED();

END_METHOD
