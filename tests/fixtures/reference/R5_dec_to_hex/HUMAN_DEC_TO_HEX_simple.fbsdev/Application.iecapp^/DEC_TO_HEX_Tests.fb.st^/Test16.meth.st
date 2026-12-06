METHOD Test16
VAR_INPUT
END_VAR

CoUnit.TEST('Test16');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.DecimalValue := 2147483647;

// Act
sut();

// Assert: Outputs
AssertEquals_STRING('7FFFFFFF', sut.HexString, 'Test16 failed for HexString');

CoUnit.TEST_FINISHED();

END_METHOD
