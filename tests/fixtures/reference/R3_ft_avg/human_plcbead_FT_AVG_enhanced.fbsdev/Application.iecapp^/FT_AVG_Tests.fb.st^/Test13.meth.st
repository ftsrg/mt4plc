METHOD Test13
VAR_INPUT
END_VAR

CoUnit.TEST('Test13');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);

// --- Cycle 0 (state0) ---
// Arrange: Inputs
sut.IN := 1.5;
sut.E := TRUE;
sut.N := 2;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(1.5, sut.AVG, 0.0001, 'Test13 [state0] failed for AVG');

// --- Cycle 1 (state1) ---
// Arrange: Inputs
sut.IN := 2.5;
sut.E := TRUE;
sut.N := 2;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(2.0, sut.AVG, 0.0001, 'Test13 [state1] failed for AVG');

// --- Cycle 2 (state2) ---
// Arrange: Inputs
sut.IN := 3.5;
sut.E := TRUE;
sut.N := 2;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(3.0, sut.AVG, 0.0001, 'Test13 [state2] failed for AVG');

// --- Cycle 3 (state3) ---
// Arrange: Inputs
sut.IN := 4.5;
sut.E := TRUE;
sut.N := 2;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(4.0, sut.AVG, 0.0001, 'Test13 [state3] failed for AVG');

CoUnit.TEST_FINISHED();

END_METHOD
