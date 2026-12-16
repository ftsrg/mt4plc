METHOD Test3
VAR_INPUT
END_VAR

CoUnit.TEST('Test3');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);

// --- Cycle 0 (state0) ---
// Arrange: Inputs
sut.IN := 1.0;
sut.E := TRUE;
sut.N := 3;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(1.0, sut.AVG, 0.0001, 'Test3 [state0] failed for AVG');

// --- Cycle 1 (state1) ---
// Arrange: Inputs
sut.IN := 4.0;
sut.E := TRUE;
sut.N := 3;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(2.0, sut.AVG, 0.0001, 'Test3 [state1] failed for AVG');

// --- Cycle 2 (state2) ---
// Arrange: Inputs
sut.IN := 10.0;
sut.E := TRUE;
sut.N := 3;
sut.RST := TRUE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(10.0, sut.AVG, 0.0001, 'Test3 [state2] failed for AVG');

// --- Cycle 3 (state3) ---
// Arrange: Inputs
sut.IN := 13.0;
sut.E := TRUE;
sut.N := 3;
sut.RST := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_REAL(11.0, sut.AVG, 0.0001, 'Test3 [state3] failed for AVG');

CoUnit.TEST_FINISHED();

END_METHOD
