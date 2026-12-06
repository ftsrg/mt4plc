METHOD Test2
VAR_INPUT
END_VAR

CoUnit.TEST('Test2');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.PT := T#1s;
sut.AM := 2.0;
sut.OS := 1.0;
sut.DL := 0.25;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(TRUE, sut.Q, 'Test2 failed for Q');
AssertEquals_REAL(2.0, sut.OUT, 0.0001, 'Test2 failed for OUT');

CoUnit.TEST_FINISHED();

END_METHOD
