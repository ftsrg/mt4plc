METHOD Test10
VAR_INPUT
END_VAR

CoUnit.TEST('Test10');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);

// --- Cycle 0 (state0) ---
// Arrange: Inputs
sut.IN := -2.0;
sut.E := TRUE;
sut.N := 2;
sut.RST := TRUE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(-2.0, sut.AVG, 0.0001, 'Test10 [state0] failed for AVG');

// --- Cycle 1 (state1) ---
// Arrange: Inputs
sut.IN := 2.0;
sut.E := TRUE;
sut.N := 2;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(0.0, sut.AVG, 0.0001, 'Test10 [state1] failed for AVG');

CoUnit.TEST_FINISHED();

END_METHOD
