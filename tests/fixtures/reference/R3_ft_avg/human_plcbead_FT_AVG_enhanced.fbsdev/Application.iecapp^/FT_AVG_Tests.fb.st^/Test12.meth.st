METHOD Test12
VAR_INPUT
END_VAR

CoUnit.TEST('Test12');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);

// --- Cycle 0 (state0) ---
// Arrange: Inputs
sut.IN := 31.0;
sut.E := TRUE;
sut.N := 31;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(31.0, sut.AVG, 0.0001, 'Test12 [state0] failed for AVG');

// --- Cycle 1 (state1) ---
// Arrange: Inputs
sut.IN := 0.0;
sut.E := TRUE;
sut.N := 31;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(30.0, sut.AVG, 0.0001, 'Test12 [state1] failed for AVG');

// --- Cycle 2 (state2) ---
// Arrange: Inputs
sut.IN := 62.0;
sut.E := TRUE;
sut.N := 31;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(31.0, sut.AVG, 0.0001, 'Test12 [state2] failed for AVG');

CoUnit.TEST_FINISHED();

END_METHOD
