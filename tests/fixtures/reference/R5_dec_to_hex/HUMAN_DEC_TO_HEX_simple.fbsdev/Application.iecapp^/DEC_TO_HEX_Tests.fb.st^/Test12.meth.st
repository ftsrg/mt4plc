METHOD Test12
VAR_INPUT
END_VAR

CoUnit.TEST('Test12');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.DecimalValue := 1048576;

// Act
sut();

// Assert: Outputs
AssertEquals_STRING('100000', sut.HexString, 'Test12 failed for HexString');

CoUnit.TEST_FINISHED();

END_METHOD
