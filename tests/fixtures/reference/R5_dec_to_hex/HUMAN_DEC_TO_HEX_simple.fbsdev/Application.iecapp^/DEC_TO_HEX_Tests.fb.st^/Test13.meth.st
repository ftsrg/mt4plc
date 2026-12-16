METHOD Test13
VAR_INPUT
END_VAR

CoUnit.TEST('Test13');

sut.FB_Init(bInitRetains := FALSE, bInCopyCode := FALSE);
// Arrange: Inputs
sut.DecimalValue := 123456789;

// Act
sut();

// Assert: Outputs
AssertEquals_STRING('75BCD15', sut.HexString, 'Test13 failed for HexString');

CoUnit.TEST_FINISHED();

END_METHOD
