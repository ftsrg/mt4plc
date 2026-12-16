METHOD Test3
VAR_INPUT
END_VAR

CoUnit.TEST('Test3');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.PT := T#1s;
sut.AM := 4.0;
sut.OS := -1.0;
sut.DL := 0.75;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.Q, 'Test3 failed for Q');
AssertEquals_REAL(-3.0, sut.OUT, 0.0001, 'Test3 failed for OUT');

CoUnit.TEST_FINISHED();

END_METHOD
