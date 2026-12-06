METHOD Test0
VAR_INPUT
END_VAR

CoUnit.TEST('Test0');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);

// --- Cycle 0 (state0) ---
// Arrange: Inputs
sut.IN := 10.0;
sut.E := TRUE;
sut.N := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(10.0, sut.AVG, 0.0001, 'Test0 [state0] failed for AVG');

// --- Cycle 1 (state1) ---
// Arrange: Inputs
sut.IN := 20.0;
sut.E := TRUE;
sut.N := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(20.0, sut.AVG, 0.0001, 'Test0 [state1] failed for AVG');

// --- Cycle 2 (state2) ---
// Arrange: Inputs
sut.IN := -5.0;
sut.E := TRUE;
sut.N := 1;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(-5.0, sut.AVG, 0.0001, 'Test0 [state2] failed for AVG');

CoUnit.TEST_FINISHED();

END_METHOD
