METHOD Test3
VAR_INPUT
END_VAR

CoUnit.TEST('Test3');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.DecimalValue := 16;

// Act
sut();

// Assert: Outputs
AssertEquals_STRING('10', sut.HexString, 'Test3 failed for HexString');

CoUnit.TEST_FINISHED();

END_METHOD
