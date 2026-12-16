METHOD Test10
VAR_INPUT
END_VAR

CoUnit.TEST('Test10');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);

// --- Cycle 0 (state0) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#00000001;
sut.IN1 := DWORD#16#00000001;
sut.IN2 := DWORD#16#00000001;
sut.IN3 := DWORD#16#00000001;
sut.CLK := TRUE;
sut.STEPS := 2;
sut.REP := 0;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(TRUE, sut.Q0, 'Test10 [state0] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test10 [state0] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test10 [state0] failed for Q2');
AssertEquals_BOOL(TRUE, sut.Q3, 'Test10 [state0] failed for Q3');
AssertEquals_INT(1, sut.CNT, 'Test10 [state0] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test10 [state0] failed for RUN');

// --- Cycle 1 (state1) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#FFFFFFFF;
sut.IN1 := DWORD#16#FFFFFFFF;
sut.IN2 := DWORD#16#FFFFFFFF;
sut.IN3 := DWORD#16#FFFFFFFF;
sut.CLK := FALSE;
sut.STEPS := 2;
sut.REP := 0;
sut.RST := TRUE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test10 [state1] failed for Q0');
AssertEquals_BOOL(FALSE, sut.Q1, 'Test10 [state1] failed for Q1');
AssertEquals_BOOL(FALSE, sut.Q2, 'Test10 [state1] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test10 [state1] failed for Q3');
AssertEquals_INT(0, sut.CNT, 'Test10 [state1] failed for CNT');
AssertEquals_BOOL(FALSE, sut.RUN, 'Test10 [state1] failed for RUN');

CoUnit.TEST_FINISHED();

END_METHOD
