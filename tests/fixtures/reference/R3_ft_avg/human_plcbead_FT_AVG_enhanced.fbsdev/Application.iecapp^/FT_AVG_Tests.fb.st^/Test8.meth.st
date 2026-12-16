METHOD Test8
VAR_INPUT
END_VAR

CoUnit.TEST('Test8');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);

// --- Cycle 0 (state0) ---
// Arrange: Inputs
sut.IN := 0.0;
sut.E := TRUE;
sut.N := 4;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(0.0, sut.AVG, 0.0001, 'Test8 [state0] failed for AVG');

// --- Cycle 1 (state1) ---
// Arrange: Inputs
sut.IN := 4.0;
sut.E := TRUE;
sut.N := 4;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(1.0, sut.AVG, 0.0001, 'Test8 [state1] failed for AVG');

// --- Cycle 2 (state2) ---
// Arrange: Inputs
sut.IN := 6.0;
sut.E := TRUE;
sut.N := 2;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(4.0, sut.AVG, 0.0001, 'Test8 [state2] failed for AVG');

// --- Cycle 3 (state3) ---
// Arrange: Inputs
sut.IN := 8.0;
sut.E := TRUE;
sut.N := 2;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(8.0, sut.AVG, 0.0001, 'Test8 [state3] failed for AVG');

// --- Cycle 4 (state4) ---
// Arrange: Inputs
sut.IN := 10.0;
sut.E := TRUE;
sut.N := 2;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(10.0, sut.AVG, 0.0001, 'Test8 [state4] failed for AVG');

CoUnit.TEST_FINISHED();

END_METHOD
