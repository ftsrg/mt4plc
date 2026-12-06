METHOD Test2
VAR_INPUT
END_VAR

CoUnit.TEST('Test2');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);

// --- Cycle 0 (state0) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#0000000A;
sut.IN1 := DWORD#16#00000005;
sut.IN2 := DWORD#16#0000000F;
sut.IN3 := DWORD#16#00000000;
sut.CLK := TRUE;
sut.STEPS := 4;
sut.REP := 0;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test2 [state0] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test2 [state0] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test2 [state0] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test2 [state0] failed for Q3');
AssertEquals_INT(1, sut.CNT, 'Test2 [state0] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test2 [state0] failed for RUN');

// --- Cycle 1 (state1) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#0000000A;
sut.IN1 := DWORD#16#00000005;
sut.IN2 := DWORD#16#0000000F;
sut.IN3 := DWORD#16#00000000;
sut.CLK := TRUE;
sut.STEPS := 4;
sut.REP := 0;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(TRUE, sut.Q0, 'Test2 [state1] failed for Q0');
AssertEquals_BOOL(FALSE, sut.Q1, 'Test2 [state1] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test2 [state1] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test2 [state1] failed for Q3');
AssertEquals_INT(2, sut.CNT, 'Test2 [state1] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test2 [state1] failed for RUN');

// --- Cycle 2 (state2) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#0000000A;
sut.IN1 := DWORD#16#00000005;
sut.IN2 := DWORD#16#0000000F;
sut.IN3 := DWORD#16#00000000;
sut.CLK := TRUE;
sut.STEPS := 4;
sut.REP := 0;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test2 [state2] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test2 [state2] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test2 [state2] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test2 [state2] failed for Q3');
AssertEquals_INT(3, sut.CNT, 'Test2 [state2] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test2 [state2] failed for RUN');

// --- Cycle 3 (state3) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#0000000A;
sut.IN1 := DWORD#16#00000005;
sut.IN2 := DWORD#16#0000000F;
sut.IN3 := DWORD#16#00000000;
sut.CLK := TRUE;
sut.STEPS := 4;
sut.REP := 0;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(TRUE, sut.Q0, 'Test2 [state3] failed for Q0');
AssertEquals_BOOL(FALSE, sut.Q1, 'Test2 [state3] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test2 [state3] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test2 [state3] failed for Q3');
AssertEquals_INT(4, sut.CNT, 'Test2 [state3] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test2 [state3] failed for RUN');

// --- Cycle 4 (state4) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#0000000A;
sut.IN1 := DWORD#16#00000005;
sut.IN2 := DWORD#16#0000000F;
sut.IN3 := DWORD#16#00000000;
sut.CLK := TRUE;
sut.STEPS := 4;
sut.REP := 0;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test2 [state4] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test2 [state4] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test2 [state4] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test2 [state4] failed for Q3');
AssertEquals_INT(1, sut.CNT, 'Test2 [state4] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test2 [state4] failed for RUN');

// --- Cycle 5 (state5) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#00000003;
sut.IN1 := DWORD#16#0000000C;
sut.IN2 := DWORD#16#00000008;
sut.IN3 := DWORD#16#00000001;
sut.CLK := TRUE;
sut.STEPS := 4;
sut.REP := 0;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(TRUE, sut.Q0, 'Test2 [state5] failed for Q0');
AssertEquals_BOOL(FALSE, sut.Q1, 'Test2 [state5] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test2 [state5] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test2 [state5] failed for Q3');
AssertEquals_INT(2, sut.CNT, 'Test2 [state5] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test2 [state5] failed for RUN');

CoUnit.TEST_FINISHED();

END_METHOD
