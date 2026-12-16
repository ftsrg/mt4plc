METHOD Test3
VAR_INPUT
END_VAR

CoUnit.TEST('Test3');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);

// --- Cycle 0 (state0) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#00000007;
sut.IN1 := DWORD#16#00000002;
sut.IN2 := DWORD#16#00000004;
sut.IN3 := DWORD#16#00000001;
sut.CLK := TRUE;
sut.STEPS := 3;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(TRUE, sut.Q0, 'Test3 [state0] failed for Q0');
AssertEquals_BOOL(FALSE, sut.Q1, 'Test3 [state0] failed for Q1');
AssertEquals_BOOL(FALSE, sut.Q2, 'Test3 [state0] failed for Q2');
AssertEquals_BOOL(TRUE, sut.Q3, 'Test3 [state0] failed for Q3');
AssertEquals_INT(1, sut.CNT, 'Test3 [state0] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test3 [state0] failed for RUN');

// --- Cycle 1 (state1) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#00000007;
sut.IN1 := DWORD#16#00000002;
sut.IN2 := DWORD#16#00000004;
sut.IN3 := DWORD#16#00000001;
sut.CLK := TRUE;
sut.STEPS := 3;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(TRUE, sut.Q0, 'Test3 [state1] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test3 [state1] failed for Q1');
AssertEquals_BOOL(FALSE, sut.Q2, 'Test3 [state1] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test3 [state1] failed for Q3');
AssertEquals_INT(2, sut.CNT, 'Test3 [state1] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test3 [state1] failed for RUN');

// --- Cycle 2 (state2) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#00000007;
sut.IN1 := DWORD#16#00000002;
sut.IN2 := DWORD#16#00000004;
sut.IN3 := DWORD#16#00000001;
sut.CLK := TRUE;
sut.STEPS := 3;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(TRUE, sut.Q0, 'Test3 [state2] failed for Q0');
AssertEquals_BOOL(FALSE, sut.Q1, 'Test3 [state2] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test3 [state2] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test3 [state2] failed for Q3');
AssertEquals_INT(3, sut.CNT, 'Test3 [state2] failed for CNT');
AssertEquals_BOOL(FALSE, sut.RUN, 'Test3 [state2] failed for RUN');

// --- Cycle 3 (state3) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#FFFFFFFF;
sut.IN1 := DWORD#16#FFFFFFFF;
sut.IN2 := DWORD#16#FFFFFFFF;
sut.IN3 := DWORD#16#FFFFFFFF;
sut.CLK := TRUE;
sut.STEPS := 3;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(TRUE, sut.Q0, 'Test3 [state3] failed for Q0');
AssertEquals_BOOL(FALSE, sut.Q1, 'Test3 [state3] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test3 [state3] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test3 [state3] failed for Q3');
AssertEquals_INT(3, sut.CNT, 'Test3 [state3] failed for CNT');
AssertEquals_BOOL(FALSE, sut.RUN, 'Test3 [state3] failed for RUN');

CoUnit.TEST_FINISHED();

END_METHOD
