METHOD Test7
VAR_INPUT
END_VAR

CoUnit.TEST('Test7');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);

// --- Cycle 0 (state0) ---
// Arrange: Inputs
sut.IN := 33.0;
sut.E := TRUE;
sut.N := 33;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(33.0, sut.AVG, 0.0001, 'Test7 [state0] failed for AVG');

// --- Cycle 1 (state1) ---
// Arrange: Inputs
sut.IN := 66.0;
sut.E := TRUE;
sut.N := 33;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(34.0, sut.AVG, 0.0001, 'Test7 [state1] failed for AVG');

// --- Cycle 2 (state2) ---
// Arrange: Inputs
sut.IN := 0.0;
sut.E := TRUE;
sut.N := 33;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(33.0, sut.AVG, 0.0001, 'Test7 [state2] failed for AVG');

CoUnit.TEST_FINISHED();

END_METHOD
