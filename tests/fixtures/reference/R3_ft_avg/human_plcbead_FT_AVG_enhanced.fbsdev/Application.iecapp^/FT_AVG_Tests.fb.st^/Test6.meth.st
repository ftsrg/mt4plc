METHOD Test6
VAR_INPUT
END_VAR

CoUnit.TEST('Test6');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);

// --- Cycle 0 (state0) ---
// Arrange: Inputs
sut.IN := 32.0;
sut.E := TRUE;
sut.N := 32;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(32.0, sut.AVG, 0.0001, 'Test6 [state0] failed for AVG');

// --- Cycle 1 (state1) ---
// Arrange: Inputs
sut.IN := 64.0;
sut.E := TRUE;
sut.N := 32;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(33.0, sut.AVG, 0.0001, 'Test6 [state1] failed for AVG');

// --- Cycle 2 (state2) ---
// Arrange: Inputs
sut.IN := 0.0;
sut.E := TRUE;
sut.N := 32;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(32.0, sut.AVG, 0.0001, 'Test6 [state2] failed for AVG');

CoUnit.TEST_FINISHED();

END_METHOD
