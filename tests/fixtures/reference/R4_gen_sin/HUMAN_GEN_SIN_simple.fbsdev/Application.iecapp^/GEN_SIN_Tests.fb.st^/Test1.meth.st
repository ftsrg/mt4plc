METHOD Test1
VAR_INPUT
END_VAR

CoUnit.TEST('Test1');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.PT := T#1s;
sut.AM := 2.0;
sut.OS := 1.0;
sut.DL := 0.0;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(TRUE, sut.Q, 'Test1 failed for Q');
AssertEquals_REAL(1.0, sut.OUT, 0.0001, 'Test1 failed for OUT');

CoUnit.TEST_FINISHED();

END_METHOD
