METHOD Test11
VAR_INPUT
END_VAR

CoUnit.TEST('Test11');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);

// --- Cycle 0 (state0) ---
// Arrange: Inputs
sut.IN := -4.0;
sut.E := TRUE;
sut.N := 4;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(-4.0, sut.AVG, 0.0001, 'Test11 [state0] failed for AVG');

// --- Cycle 1 (state1) ---
// Arrange: Inputs
sut.IN := 0.0;
sut.E := TRUE;
sut.N := 4;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(-3.0, sut.AVG, 0.0001, 'Test11 [state1] failed for AVG');

// --- Cycle 2 (state2) ---
// Arrange: Inputs
sut.IN := 4.0;
sut.E := TRUE;
sut.N := 4;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(-1.0, sut.AVG, 0.0001, 'Test11 [state2] failed for AVG');

// --- Cycle 3 (state3) ---
// Arrange: Inputs
sut.IN := 8.0;
sut.E := TRUE;
sut.N := 4;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(2.0, sut.AVG, 0.0001, 'Test11 [state3] failed for AVG');

// --- Cycle 4 (state4) ---
// Arrange: Inputs
sut.IN := 12.0;
sut.E := TRUE;
sut.N := 4;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(6.0, sut.AVG, 0.0001, 'Test11 [state4] failed for AVG');

// --- Cycle 5 (state5) ---
// Arrange: Inputs
sut.IN := 16.0;
sut.E := TRUE;
sut.N := 4;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(10.0, sut.AVG, 0.0001, 'Test11 [state5] failed for AVG');

CoUnit.TEST_FINISHED();

END_METHOD
