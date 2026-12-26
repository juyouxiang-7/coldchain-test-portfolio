import allure

# 函数内部动态添加allure参数
def allure_init(case):
    feature = case.get("feature")
    story = case.get("story")
    title = case.get("title")
    allure.dynamic.feature(feature)
    allure.dynamic.story(story)
    allure.dynamic.title(title)