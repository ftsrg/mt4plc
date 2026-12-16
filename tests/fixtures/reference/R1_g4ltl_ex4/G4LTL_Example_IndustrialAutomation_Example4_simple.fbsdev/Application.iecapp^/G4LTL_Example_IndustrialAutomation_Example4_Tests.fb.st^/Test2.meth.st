METHOD Test2
VAR_INPUT
END_VAR

CoUnit.TEST('Test2');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.x0 := FALSE;
sut.x1 := TRUE;
sut.x2 := FALSE;
sut.x3 := FALSE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.y0, 'Test2 failed for y0');
AssertEquals_BOOL(FALSE, sut.y1, 'Test2 failed for y1');

CoUnit.TEST_FINISHED();

END_METHOD
