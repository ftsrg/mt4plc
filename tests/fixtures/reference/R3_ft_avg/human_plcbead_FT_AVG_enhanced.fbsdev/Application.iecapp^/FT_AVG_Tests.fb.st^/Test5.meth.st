METHOD Test5
VAR_INPUT
END_VAR

CoUnit.TEST('Test5');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);

// --- Cycle 0 (state0) ---
// Arrange: Inputs
sut.IN := 8.0;
sut.E := TRUE;
sut.N := -32768;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(8.0, sut.AVG, 0.0001, 'Test5 [state0] failed for AVG');

// --- Cycle 1 (state1) ---
// Arrange: Inputs
sut.IN := 20.0;
sut.E := TRUE;
sut.N := -32768;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(8.0, sut.AVG, 0.0001, 'Test5 [state1] failed for AVG');

// --- Cycle 2 (state2) ---
// Arrange: Inputs
sut.IN := 30.0;
sut.E := TRUE;
sut.N := -32768;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(8.0, sut.AVG, 0.0001, 'Test5 [state2] failed for AVG');

CoUnit.TEST_FINISHED();

END_METHOD
