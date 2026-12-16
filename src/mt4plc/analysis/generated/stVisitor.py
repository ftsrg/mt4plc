# Generated from st.g4 by ANTLR 4.13.2
from antlr4 import *
if "." in __name__:
    from .stParser import stParser
else:
    from stParser import stParser

# This class defines a complete generic visitor for a parse tree produced by stParser.

class stVisitor(ParseTreeVisitor):

    # Visit a parse tree produced by stParser#r.
    def visitR(self, ctx:stParser.RContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#whileStatement.
    def visitWhileStatement(self, ctx:stParser.WhileStatementContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#forStatement.
    def visitForStatement(self, ctx:stParser.ForStatementContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#ifStatement.
    def visitIfStatement(self, ctx:stParser.IfStatementContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#whileCondition.
    def visitWhileCondition(self, ctx:stParser.WhileConditionContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#whileBlockStatements.
    def visitWhileBlockStatements(self, ctx:stParser.WhileBlockStatementsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#repeatStatement.
    def visitRepeatStatement(self, ctx:stParser.RepeatStatementContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#switchStatement.
    def visitSwitchStatement(self, ctx:stParser.SwitchStatementContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#block.
    def visitBlock(self, ctx:stParser.BlockContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#dataBlock.
    def visitDataBlock(self, ctx:stParser.DataBlockContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#typeBlock.
    def visitTypeBlock(self, ctx:stParser.TypeBlockContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#fbBlock.
    def visitFbBlock(self, ctx:stParser.FbBlockContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#fcBlock.
    def visitFcBlock(self, ctx:stParser.FcBlockContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#prgBlock.
    def visitPrgBlock(self, ctx:stParser.PrgBlockContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#methodBlock.
    def visitMethodBlock(self, ctx:stParser.MethodBlockContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#blockName.
    def visitBlockName(self, ctx:stParser.BlockNameContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#dbInstanceName.
    def visitDbInstanceName(self, ctx:stParser.DbInstanceNameContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#structType.
    def visitStructType(self, ctx:stParser.StructTypeContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#variableDefinitions.
    def visitVariableDefinitions(self, ctx:stParser.VariableDefinitionsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#variableDefinition.
    def visitVariableDefinition(self, ctx:stParser.VariableDefinitionContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#weirdThing.
    def visitWeirdThing(self, ctx:stParser.WeirdThingContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#variableType.
    def visitVariableType(self, ctx:stParser.VariableTypeContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#udtType.
    def visitUdtType(self, ctx:stParser.UdtTypeContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#elementaryType.
    def visitElementaryType(self, ctx:stParser.ElementaryTypeContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#arrayType.
    def visitArrayType(self, ctx:stParser.ArrayTypeContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#arrayRange.
    def visitArrayRange(self, ctx:stParser.ArrayRangeContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#dbAssignments.
    def visitDbAssignments(self, ctx:stParser.DbAssignmentsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#dbAssignment.
    def visitDbAssignment(self, ctx:stParser.DbAssignmentContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#nonRetainBlock.
    def visitNonRetainBlock(self, ctx:stParser.NonRetainBlockContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#blockVarDeclarations.
    def visitBlockVarDeclarations(self, ctx:stParser.BlockVarDeclarationsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#blockTempVars.
    def visitBlockTempVars(self, ctx:stParser.BlockTempVarsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#blockInOutDeclarations.
    def visitBlockInOutDeclarations(self, ctx:stParser.BlockInOutDeclarationsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#blockInputDeclarations.
    def visitBlockInputDeclarations(self, ctx:stParser.BlockInputDeclarationsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#blockOutputDeclarations.
    def visitBlockOutputDeclarations(self, ctx:stParser.BlockOutputDeclarationsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#blockConstDeclarations.
    def visitBlockConstDeclarations(self, ctx:stParser.BlockConstDeclarationsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#blockStaticDeclarations.
    def visitBlockStaticDeclarations(self, ctx:stParser.BlockStaticDeclarationsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#blockLabelDeclarations.
    def visitBlockLabelDeclarations(self, ctx:stParser.BlockLabelDeclarationsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#blockFunctionality.
    def visitBlockFunctionality(self, ctx:stParser.BlockFunctionalityContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#function_type.
    def visitFunction_type(self, ctx:stParser.Function_typeContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#stat.
    def visitStat(self, ctx:stParser.StatContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#functionStatement.
    def visitFunctionStatement(self, ctx:stParser.FunctionStatementContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#labelStatment.
    def visitLabelStatment(self, ctx:stParser.LabelStatmentContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#forInitialCondition.
    def visitForInitialCondition(self, ctx:stParser.ForInitialConditionContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#forEndCondition.
    def visitForEndCondition(self, ctx:stParser.ForEndConditionContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#forStepCondition.
    def visitForStepCondition(self, ctx:stParser.ForStepConditionContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#forBlockStatements.
    def visitForBlockStatements(self, ctx:stParser.ForBlockStatementsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#ifCondition.
    def visitIfCondition(self, ctx:stParser.IfConditionContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#ifBlockStatments.
    def visitIfBlockStatments(self, ctx:stParser.IfBlockStatmentsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#switchBlock.
    def visitSwitchBlock(self, ctx:stParser.SwitchBlockContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#switchLabel.
    def visitSwitchLabel(self, ctx:stParser.SwitchLabelContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#switchLabelConstant.
    def visitSwitchLabelConstant(self, ctx:stParser.SwitchLabelConstantContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#switchBlockStatements.
    def visitSwitchBlockStatements(self, ctx:stParser.SwitchBlockStatementsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#defualtswitchBlockStatements.
    def visitDefualtswitchBlockStatements(self, ctx:stParser.DefualtswitchBlockStatementsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#assignmentStatement.
    def visitAssignmentStatement(self, ctx:stParser.AssignmentStatementContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#leftHandAssignment.
    def visitLeftHandAssignment(self, ctx:stParser.LeftHandAssignmentContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#rightHandAssignment.
    def visitRightHandAssignment(self, ctx:stParser.RightHandAssignmentContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#expr.
    def visitExpr(self, ctx:stParser.ExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#functionParameterExpression.
    def visitFunctionParameterExpression(self, ctx:stParser.FunctionParameterExpressionContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#constant.
    def visitConstant(self, ctx:stParser.ConstantContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#expressionName.
    def visitExpressionName(self, ctx:stParser.ExpressionNameContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#ambiguousName.
    def visitAmbiguousName(self, ctx:stParser.AmbiguousNameContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#identifierIndex.
    def visitIdentifierIndex(self, ctx:stParser.IdentifierIndexContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by stParser#identifierIndexValue.
    def visitIdentifierIndexValue(self, ctx:stParser.IdentifierIndexValueContext):
        return self.visitChildren(ctx)



del stParser