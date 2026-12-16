METHOD Test9
VAR_INPUT
END_VAR

CoUnit.TEST('Test9');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);

// --- Cycle 0 (state0) ---
// Arrange: Inputs
sut.IN := 7.0;
sut.E := FALSE;
sut.N := 5;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(7.0, sut.AVG, 0.0001, 'Test9 [state0] failed for AVG');

// --- Cycle 1 (state1) ---
// Arrange: Inputs
sut.IN := 9.0;
sut.E := FALSE;
sut.N := 5;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(7.0, sut.AVG, 0.0001, 'Test9 [state1] failed for AVG');

// --- Cycle 2 (state2) ---
// Arrange: Inputs
sut.IN := 12.0;
sut.E := TRUE;
sut.N := 5;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(8.0, sut.AVG, 0.0001, 'Test9 [state2] failed for AVG');

CoUnit.TEST_FINISHED();

END_METHOD
