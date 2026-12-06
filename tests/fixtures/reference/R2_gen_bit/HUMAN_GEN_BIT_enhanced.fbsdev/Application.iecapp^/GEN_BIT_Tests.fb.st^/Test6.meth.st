METHOD Test6
VAR_INPUT
END_VAR

CoUnit.TEST('Test6');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);

// --- Cycle 0 (state0) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state0] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state0] failed for Q1');
AssertEquals_BOOL(FALSE, sut.Q2, 'Test6 [state0] failed for Q2');
AssertEquals_BOOL(TRUE, sut.Q3, 'Test6 [state0] failed for Q3');
AssertEquals_INT(1, sut.CNT, 'Test6 [state0] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state0] failed for RUN');

// --- Cycle 1 (state1) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state1] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state1] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test6 [state1] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test6 [state1] failed for Q3');
AssertEquals_INT(2, sut.CNT, 'Test6 [state1] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state1] failed for RUN');

// --- Cycle 2 (state2) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state2] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state2] failed for Q1');
AssertEquals_BOOL(FALSE, sut.Q2, 'Test6 [state2] failed for Q2');
AssertEquals_BOOL(TRUE, sut.Q3, 'Test6 [state2] failed for Q3');
AssertEquals_INT(3, sut.CNT, 'Test6 [state2] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state2] failed for RUN');

// --- Cycle 3 (state3) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state3] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state3] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test6 [state3] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test6 [state3] failed for Q3');
AssertEquals_INT(4, sut.CNT, 'Test6 [state3] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state3] failed for RUN');

// --- Cycle 4 (state4) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state4] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state4] failed for Q1');
AssertEquals_BOOL(FALSE, sut.Q2, 'Test6 [state4] failed for Q2');
AssertEquals_BOOL(TRUE, sut.Q3, 'Test6 [state4] failed for Q3');
AssertEquals_INT(5, sut.CNT, 'Test6 [state4] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state4] failed for RUN');

// --- Cycle 5 (state5) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state5] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state5] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test6 [state5] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test6 [state5] failed for Q3');
AssertEquals_INT(6, sut.CNT, 'Test6 [state5] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state5] failed for RUN');

// --- Cycle 6 (state6) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state6] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state6] failed for Q1');
AssertEquals_BOOL(FALSE, sut.Q2, 'Test6 [state6] failed for Q2');
AssertEquals_BOOL(TRUE, sut.Q3, 'Test6 [state6] failed for Q3');
AssertEquals_INT(7, sut.CNT, 'Test6 [state6] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state6] failed for RUN');

// --- Cycle 7 (state7) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state7] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state7] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test6 [state7] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test6 [state7] failed for Q3');
AssertEquals_INT(8, sut.CNT, 'Test6 [state7] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state7] failed for RUN');

// --- Cycle 8 (state8) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state8] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state8] failed for Q1');
AssertEquals_BOOL(FALSE, sut.Q2, 'Test6 [state8] failed for Q2');
AssertEquals_BOOL(TRUE, sut.Q3, 'Test6 [state8] failed for Q3');
AssertEquals_INT(9, sut.CNT, 'Test6 [state8] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state8] failed for RUN');

// --- Cycle 9 (state9) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state9] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state9] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test6 [state9] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test6 [state9] failed for Q3');
AssertEquals_INT(10, sut.CNT, 'Test6 [state9] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state9] failed for RUN');

// --- Cycle 10 (state10) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state10] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state10] failed for Q1');
AssertEquals_BOOL(FALSE, sut.Q2, 'Test6 [state10] failed for Q2');
AssertEquals_BOOL(TRUE, sut.Q3, 'Test6 [state10] failed for Q3');
AssertEquals_INT(11, sut.CNT, 'Test6 [state10] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state10] failed for RUN');

// --- Cycle 11 (state11) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state11] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state11] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test6 [state11] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test6 [state11] failed for Q3');
AssertEquals_INT(12, sut.CNT, 'Test6 [state11] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state11] failed for RUN');

// --- Cycle 12 (state12) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state12] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state12] failed for Q1');
AssertEquals_BOOL(FALSE, sut.Q2, 'Test6 [state12] failed for Q2');
AssertEquals_BOOL(TRUE, sut.Q3, 'Test6 [state12] failed for Q3');
AssertEquals_INT(13, sut.CNT, 'Test6 [state12] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state12] failed for RUN');

// --- Cycle 13 (state13) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state13] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state13] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test6 [state13] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test6 [state13] failed for Q3');
AssertEquals_INT(14, sut.CNT, 'Test6 [state13] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state13] failed for RUN');

// --- Cycle 14 (state14) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state14] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state14] failed for Q1');
AssertEquals_BOOL(FALSE, sut.Q2, 'Test6 [state14] failed for Q2');
AssertEquals_BOOL(TRUE, sut.Q3, 'Test6 [state14] failed for Q3');
AssertEquals_INT(15, sut.CNT, 'Test6 [state14] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state14] failed for RUN');

// --- Cycle 15 (state15) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state15] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state15] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test6 [state15] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test6 [state15] failed for Q3');
AssertEquals_INT(16, sut.CNT, 'Test6 [state15] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state15] failed for RUN');

// --- Cycle 16 (state16) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state16] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state16] failed for Q1');
AssertEquals_BOOL(FALSE, sut.Q2, 'Test6 [state16] failed for Q2');
AssertEquals_BOOL(TRUE, sut.Q3, 'Test6 [state16] failed for Q3');
AssertEquals_INT(17, sut.CNT, 'Test6 [state16] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state16] failed for RUN');

// --- Cycle 17 (state17) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state17] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state17] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test6 [state17] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test6 [state17] failed for Q3');
AssertEquals_INT(18, sut.CNT, 'Test6 [state17] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state17] failed for RUN');

// --- Cycle 18 (state18) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state18] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state18] failed for Q1');
AssertEquals_BOOL(FALSE, sut.Q2, 'Test6 [state18] failed for Q2');
AssertEquals_BOOL(TRUE, sut.Q3, 'Test6 [state18] failed for Q3');
AssertEquals_INT(19, sut.CNT, 'Test6 [state18] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state18] failed for RUN');

// --- Cycle 19 (state19) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state19] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state19] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test6 [state19] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test6 [state19] failed for Q3');
AssertEquals_INT(20, sut.CNT, 'Test6 [state19] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state19] failed for RUN');

// --- Cycle 20 (state20) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state20] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state20] failed for Q1');
AssertEquals_BOOL(FALSE, sut.Q2, 'Test6 [state20] failed for Q2');
AssertEquals_BOOL(TRUE, sut.Q3, 'Test6 [state20] failed for Q3');
AssertEquals_INT(21, sut.CNT, 'Test6 [state20] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state20] failed for RUN');

// --- Cycle 21 (state21) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state21] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state21] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test6 [state21] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test6 [state21] failed for Q3');
AssertEquals_INT(22, sut.CNT, 'Test6 [state21] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state21] failed for RUN');

// --- Cycle 22 (state22) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state22] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state22] failed for Q1');
AssertEquals_BOOL(FALSE, sut.Q2, 'Test6 [state22] failed for Q2');
AssertEquals_BOOL(TRUE, sut.Q3, 'Test6 [state22] failed for Q3');
AssertEquals_INT(23, sut.CNT, 'Test6 [state22] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state22] failed for RUN');

// --- Cycle 23 (state23) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state23] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state23] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test6 [state23] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test6 [state23] failed for Q3');
AssertEquals_INT(24, sut.CNT, 'Test6 [state23] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state23] failed for RUN');

// --- Cycle 24 (state24) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state24] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state24] failed for Q1');
AssertEquals_BOOL(FALSE, sut.Q2, 'Test6 [state24] failed for Q2');
AssertEquals_BOOL(TRUE, sut.Q3, 'Test6 [state24] failed for Q3');
AssertEquals_INT(25, sut.CNT, 'Test6 [state24] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state24] failed for RUN');

// --- Cycle 25 (state25) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state25] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state25] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test6 [state25] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test6 [state25] failed for Q3');
AssertEquals_INT(26, sut.CNT, 'Test6 [state25] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state25] failed for RUN');

// --- Cycle 26 (state26) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state26] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state26] failed for Q1');
AssertEquals_BOOL(FALSE, sut.Q2, 'Test6 [state26] failed for Q2');
AssertEquals_BOOL(TRUE, sut.Q3, 'Test6 [state26] failed for Q3');
AssertEquals_INT(27, sut.CNT, 'Test6 [state26] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state26] failed for RUN');

// --- Cycle 27 (state27) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state27] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state27] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test6 [state27] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test6 [state27] failed for Q3');
AssertEquals_INT(28, sut.CNT, 'Test6 [state27] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state27] failed for RUN');

// --- Cycle 28 (state28) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state28] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state28] failed for Q1');
AssertEquals_BOOL(FALSE, sut.Q2, 'Test6 [state28] failed for Q2');
AssertEquals_BOOL(TRUE, sut.Q3, 'Test6 [state28] failed for Q3');
AssertEquals_INT(29, sut.CNT, 'Test6 [state28] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state28] failed for RUN');

// --- Cycle 29 (state29) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state29] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state29] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test6 [state29] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test6 [state29] failed for Q3');
AssertEquals_INT(30, sut.CNT, 'Test6 [state29] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state29] failed for RUN');

// --- Cycle 30 (state30) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q0, 'Test6 [state30] failed for Q0');
AssertEquals_BOOL(TRUE, sut.Q1, 'Test6 [state30] failed for Q1');
AssertEquals_BOOL(FALSE, sut.Q2, 'Test6 [state30] failed for Q2');
AssertEquals_BOOL(TRUE, sut.Q3, 'Test6 [state30] failed for Q3');
AssertEquals_INT(31, sut.CNT, 'Test6 [state30] failed for CNT');
AssertEquals_BOOL(TRUE, sut.RUN, 'Test6 [state30] failed for RUN');

// --- Cycle 31 (state31) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#80000000;
sut.IN1 := DWORD#16#7FFFFFFF;
sut.IN2 := DWORD#16#AAAAAAAA;
sut.IN3 := DWORD#16#55555555;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(TRUE, sut.Q0, 'Test6 [state31] failed for Q0');
AssertEquals_BOOL(FALSE, sut.Q1, 'Test6 [state31] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test6 [state31] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test6 [state31] failed for Q3');
AssertEquals_INT(32, sut.CNT, 'Test6 [state31] failed for CNT');
AssertEquals_BOOL(FALSE, sut.RUN, 'Test6 [state31] failed for RUN');

// --- Cycle 32 (state32) ---
// Arrange: Inputs
sut.IN0 := DWORD#16#00000000;
sut.IN1 := DWORD#16#00000000;
sut.IN2 := DWORD#16#00000000;
sut.IN3 := DWORD#16#00000000;
sut.CLK := TRUE;
sut.STEPS := 32;
sut.REP := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(TRUE, sut.Q0, 'Test6 [state32] failed for Q0');
AssertEquals_BOOL(FALSE, sut.Q1, 'Test6 [state32] failed for Q1');
AssertEquals_BOOL(TRUE, sut.Q2, 'Test6 [state32] failed for Q2');
AssertEquals_BOOL(FALSE, sut.Q3, 'Test6 [state32] failed for Q3');
AssertEquals_INT(32, sut.CNT, 'Test6 [state32] failed for CNT');
AssertEquals_BOOL(FALSE, sut.RUN, 'Test6 [state32] failed for RUN');

CoUnit.TEST_FINISHED();

END_METHOD
