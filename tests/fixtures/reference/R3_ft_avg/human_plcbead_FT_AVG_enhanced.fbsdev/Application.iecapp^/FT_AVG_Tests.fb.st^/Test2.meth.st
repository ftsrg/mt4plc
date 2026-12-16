METHOD Test2
VAR_INPUT
END_VAR

CoUnit.TEST('Test2');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);

// --- Cycle 0 (state0) ---
// Arrange: Inputs
sut.IN := 3.0;
sut.E := TRUE;
sut.N := 3;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(3.0, sut.AVG, 0.0001, 'Test2 [state0] failed for AVG');

// --- Cycle 1 (state1) ---
// Arrange: Inputs
sut.IN := 9.0;
sut.E := FALSE;
sut.N := 3;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(3.0, sut.AVG, 0.0001, 'Test2 [state1] failed for AVG');

// --- Cycle 2 (state2) ---
// Arrange: Inputs
sut.IN := 6.0;
sut.E := TRUE;
sut.N := 3;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(4.0, sut.AVG, 0.0001, 'Test2 [state2] failed for AVG');

// --- Cycle 3 (state3) ---
// Arrange: Inputs
sut.IN := 12.0;
sut.E := TRUE;
sut.N := 3;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(7.0, sut.AVG, 0.0001, 'Test2 [state3] failed for AVG');

CoUnit.TEST_FINISHED();

END_METHOD
