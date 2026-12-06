METHOD Test4
VAR_INPUT
END_VAR

CoUnit.TEST('Test4');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.PT := T#2s;
sut.AM := -2.0;
sut.OS := 3.0;
sut.DL := 0.25;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(TRUE, sut.Q, 'Test4 failed for Q');
AssertEquals_REAL(2.0, sut.OUT, 0.0001, 'Test4 failed for OUT');

CoUnit.TEST_FINISHED();

END_METHOD
