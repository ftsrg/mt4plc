METHOD Test0
VAR_INPUT
END_VAR

CoUnit.TEST('Test0');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.PT := T#0s;
sut.AM := 1.0;
sut.OS := 0.0;
sut.DL := 0.0;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(TRUE, sut.Q, 'Test0 failed for Q');
AssertEquals_REAL(0.0, sut.OUT, 0.0001, 'Test0 failed for OUT');

CoUnit.TEST_FINISHED();

END_METHOD
