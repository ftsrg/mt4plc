METHOD Test1
VAR_INPUT
END_VAR

CoUnit.TEST('Test1');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.x0 := FALSE;
sut.x1 := FALSE;
sut.x2 := TRUE;
sut.x3 := TRUE;

// Act
sut();

// Assert: Outputs
AssertEquals_BOOL(FALSE, sut.y0, 'Test1 failed for y0');
AssertEquals_BOOL(FALSE, sut.y1, 'Test1 failed for y1');

CoUnit.TEST_FINISHED();

END_METHOD
